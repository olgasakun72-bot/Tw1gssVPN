import asyncio
import http.server
import socket
import ssl
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import PROFILES, ProxyServer, initial_data, split_tls_record, write_first
from proxy_check import check_https

FIXTURES = Path(__file__).parent / 'fixtures'


class QuietHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'ok')

    def log_message(self, *args):
        pass


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = http.server.ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(FIXTURES / 'localhost-cert.pem'), str(FIXTURES / 'localhost-key.pem'))
        cls.http.socket = context.wrap_socket(cls.http.socket, server_side=True)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()

    def test_all_profiles_complete_real_tls_via_socks(self):
        client_context = ssl.create_default_context(cafile=str(FIXTURES / 'localhost-cert.pem'))
        for profile in PROFILES:
            with self.subTest(profile=profile):
                proxy = ProxyServer(0, profile)
                proxy.start()
                try:
                    with patch('proxy_check.ssl.create_default_context', return_value=client_context):
                        status, _ = check_https(f'https://localhost:{self.http.server_port}/', proxy_port=proxy.port)
                    self.assertEqual(status, 200)
                finally:
                    proxy.stop()
                self.assertFalse(proxy.is_alive())

    def test_tls_record_split_preserves_bytes_and_tail(self):
        record = b'\x16\x03\x03\x00\x04\x01abc' + b'tail'
        first, second = split_tls_record(record)
        self.assertEqual(first, b'\x16\x03\x03\x00\x01\x01')
        self.assertEqual(second, b'\x16\x03\x03\x00\x03abctail')
        self.assertIsNone(split_tls_record(record[:7]))
        self.assertIsNone(split_tls_record(b'GET / HTTP/1.1'))
        self.assertIsNone(split_tls_record(b'\x16\x03\x03\xff\xff\x01a'))

    def test_partial_client_hello_is_buffered_and_shaped(self):
        async def scenario():
            reader = asyncio.StreamReader()
            record = b'\x16\x03\x03\x00\x04\x01abc'
            reader.feed_data(record[:1])
            async def feed_rest():
                await asyncio.sleep(0.01)
                reader.feed_data(record[1:])
            feeder = asyncio.create_task(feed_rest())
            data = await initial_data(reader, True)
            await feeder
            self.assertEqual(data, record)
            class Writer:
                def __init__(self):
                    self.parts = []
                def write(self, data):
                    self.parts.append(data)
                async def drain(self):
                    pass
            writer = Writer()
            await write_first(writer, data, True, True)
            self.assertEqual(writer.parts, [b'\x16', b'\x03\x03\x00\x01\x01',
                                            b'\x16\x03\x03\x00\x03abc'])
        asyncio.run(scenario())

    def test_ipv4_connect_forwards_data(self):
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        listener.settimeout(3)
        port = listener.getsockname()[1]
        def target():
            with listener, listener.accept()[0] as conn:
                conn.settimeout(3)
                data = b''
                while len(data) < 5:
                    data += conn.recv(5 - len(data))
                conn.sendall(data.upper())
        thread = threading.Thread(target=target)
        thread.start()
        proxy = ProxyServer(0)
        proxy.start()
        try:
            with socket.create_connection(('127.0.0.1', proxy.port), timeout=3) as client:
                client.sendall(b'\x05\x01\x00')
                self.assertEqual(client.recv(2), b'\x05\x00')
                client.sendall(b'\x05\x01\x00\x01\x7f\x00\x00\x01' + port.to_bytes(2, 'big'))
                response = b''
                while len(response) < 10:
                    response += client.recv(10 - len(response))
                self.assertEqual(response[1], 0)
                client.sendall(b'hello')
                self.assertEqual(client.recv(5), b'HELLO')
        finally:
            proxy.stop()
            thread.join(timeout=3)
        self.assertFalse(thread.is_alive())

    def test_unsupported_auth_and_bind(self):
        proxy = ProxyServer(0)
        proxy.start()
        try:
            with socket.create_connection(('127.0.0.1', proxy.port)) as client:
                client.sendall(b'\x05\x01\x02')
                self.assertEqual(client.recv(2), b'\x05\xff')
            with socket.create_connection(('127.0.0.1', proxy.port)) as client:
                client.sendall(b'\x05\x01\x00')
                self.assertEqual(client.recv(2), b'\x05\x00')
                client.sendall(b'\x05\x02\x00\x01')
                self.assertEqual(client.recv(10)[1], 7)
        finally:
            proxy.stop()

    def test_conflict_and_restart(self):
        proxy = ProxyServer(0)
        port = proxy.start()
        try:
            other = ProxyServer(port)
            with self.assertRaises(OSError):
                other.start()
            other.stop()
        finally:
            proxy.stop()
        again = ProxyServer(port)
        try:
            self.assertEqual(again.start(), port)
        finally:
            again.stop()

    def test_stop_closes_active_clients(self):
        proxy = ProxyServer(0)
        proxy.start()
        client = socket.create_connection(('127.0.0.1', proxy.port))
        client.settimeout(3)
        try:
            client.sendall(b'\x05\x01\x00')
            self.assertEqual(client.recv(2), b'\x05\x00')
            proxy.stop()
            self.assertEqual(client.recv(1), b'')
            self.assertFalse(proxy.is_alive())
        finally:
            client.close()
            proxy.stop()

    def test_connect_refused_and_invalid_address_type(self):
        proxy = ProxyServer(0)
        proxy.start()
        try:
            with socket.create_connection(('127.0.0.1', proxy.port)) as client:
                client.sendall(b'\x05\x01\x00')
                self.assertEqual(client.recv(2), b'\x05\x00')
                client.sendall(b'\x05\x01\x00\x09')
                self.assertEqual(client.recv(10)[1], 8)
        finally:
            proxy.stop()


if __name__ == '__main__':
    unittest.main()
