"""Native mobile SOCKS core: real loopback TCP/TLS, no external services."""
import ctypes
import http.server
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import select
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from proxy_check import check_https


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def read_exact(sock, size):
    out = b''
    while len(out) < size:
        data = sock.recv(size - len(out))
        if not data:
            raise EOFError()
        out += data
    return out


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'ok')
    def log_message(self, *args):
        pass


class SocksRelay:
    """Tiny SOCKS5 relay used to prove the chosen server carries the traffic."""

    def __init__(self):
        self.requests = 0
        self.socket = socket.socket()
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(('127.0.0.1', 0))
        self.socket.listen(4)
        self.port = self.socket.getsockname()[1]
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _exact(self, sock, size):
        data = b''
        while len(data) < size:
            chunk = sock.recv(size - len(data))
            if not chunk:
                raise EOFError()
            data += chunk
        return data

    def _serve(self):
        while not self.stopped.is_set():
            try:
                client, _ = self.socket.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(client,), daemon=True).start()

    def _handle(self, client):
        with client:
            try:
                head = self._exact(client, 2)
                self._exact(client, head[1])
                client.sendall(b'\x05\x00')
                request = self._exact(client, 4)
                if request[3] == 1:
                    host = socket.inet_ntoa(self._exact(client, 4))
                elif request[3] == 4:
                    host = socket.inet_ntop(socket.AF_INET6, self._exact(client, 16))
                else:
                    host = self._exact(client, self._exact(client, 1)[0]).decode()
                port = int.from_bytes(self._exact(client, 2), 'big')
                with socket.create_connection((host, port), timeout=5) as remote:
                    self.requests += 1
                    client.sendall(b'\x05\x00\x00\x01' + b'\x00' * 6)
                    self._pump(client, remote)
            except (OSError, EOFError):
                return

    @staticmethod
    def _pump(client, remote):
        sockets_ = [client, remote]
        while True:
            readable, _, _ = select.select(sockets_, [], [], 10)
            if not readable:
                return
            for source in readable:
                data = source.recv(65536)
                if not data:
                    return
                (remote if source is client else client).sendall(data)

    def close(self):
        self.stopped.set()
        try:
            self.socket.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


@unittest.skipUnless(shutil.which('cc'), 'C compiler required')
class MobileCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        lib = Path(cls.temp.name) / ('libtw.dylib' if sys.platform == 'darwin' else 'libtw.so')
        args = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-fPIC', '-pthread']
        args += ['-dynamiclib'] if sys.platform == 'darwin' else ['-shared']
        subprocess.run(args + [str(ROOT / 'mobile/shared/tw_proxy.c'), '-o', str(lib)], check=True)
        cls.lib = ctypes.CDLL(str(lib))
        cls.lib.tw_proxy_start.argtypes = [ctypes.c_int, ctypes.c_int]
        cls.lib.tw_proxy_start.restype = ctypes.c_int
        cls.lib.tw_proxy_running.restype = ctypes.c_int
        cls.lib.tw_proxy_start_ex.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        cls.lib.tw_proxy_start_ex.restype = ctypes.c_int
        cls.lib.tw_proxy_bytes_sent.restype = ctypes.c_ulonglong
        cls.lib.tw_proxy_bytes_received.restype = ctypes.c_ulonglong
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(ROOT / 'tests/fixtures/localhost-cert.pem'), str(ROOT / 'tests/fixtures/localhost-key.pem'))
        cls.server.socket = context.wrap_socket(cls.server.socket, server_side=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.lib.tw_proxy_stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def tearDown(self):
        self.lib.tw_proxy_stop()
        # Workers may briefly finish after stop; don't leave them for the next test.
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            port = free_port()
            if self.lib.tw_proxy_start(port, 0) == 0:
                self.lib.tw_proxy_stop()
                break
            time.sleep(.02)
        else:
            self.fail('mobile workers did not stop')

    def test_both_profiles_real_https_and_dns(self):
        context = ssl.create_default_context(cafile=str(ROOT / 'tests/fixtures/localhost-cert.pem'))
        for split in (0, 1):
            port = free_port()
            self.assertEqual(self.lib.tw_proxy_start(port, split), 0)
            with patch('proxy_check.ssl.create_default_context', return_value=context):
                status, _ = check_https(f'https://localhost:{self.server.server_port}/', proxy_port=port)
            self.assertEqual(status, 200)
            self.lib.tw_proxy_stop()
            time.sleep(.05)

    def test_counters_measure_relayed_bytes_only(self):
        """The Speed cell needs byte totals; nothing else is recorded."""
        port = free_port()
        self.assertEqual(self.lib.tw_proxy_start(port, 0), 0)
        self.assertEqual(self.lib.tw_proxy_bytes_sent(), 0)
        self.assertEqual(self.lib.tw_proxy_bytes_received(), 0)
        with socket.create_connection(('127.0.0.1', port), timeout=5) as client:
            client.sendall(b'\x05\x01\x00')
            self.assertEqual(read_exact(client, 2), b'\x05\x00')
            target = self.server.server_port
            client.sendall(bytes([5, 1, 0, 1, 127, 0, 0, 1, target >> 8, target & 0xFF]))
            self.assertEqual(read_exact(client, 10)[1], 0)
            context = ssl.create_default_context(cafile=str(ROOT / 'tests/fixtures/localhost-cert.pem'))
            with context.wrap_socket(client, server_hostname='localhost') as secure:
                request = b'GET / HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n'
                secure.sendall(request)
                self.assertTrue(secure.recv(64))
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and self.lib.tw_proxy_bytes_received() == 0:
                time.sleep(.02)
            self.assertGreaterEqual(self.lib.tw_proxy_bytes_sent(), len(request))
            self.assertGreater(self.lib.tw_proxy_bytes_received(), 0)
        self.lib.tw_proxy_stop()
        self.assertEqual(self.lib.tw_proxy_bytes_sent(), 0)
        self.assertEqual(self.lib.tw_proxy_bytes_received(), 0)

    def test_chosen_relay_is_used_as_the_only_hop(self):
        """A picked server must actually carry the traffic, not just be listed."""
        with SocksRelay() as relay:
            port = free_port()
            self.assertEqual(self.lib.tw_proxy_start_ex(port, 0, b'127.0.0.1', relay.port), 0)
            context = ssl.create_default_context(cafile=str(ROOT / 'tests/fixtures/localhost-cert.pem'))
            with patch('proxy_check.ssl.create_default_context', return_value=context):
                status, _ = check_https(f'https://localhost:{self.server.server_port}/', proxy_port=port)
            self.assertEqual(status, 200)
            self.assertEqual(relay.requests, 1, 'the relay must see exactly one CONNECT')
            self.lib.tw_proxy_stop()

    def test_unreachable_relay_reports_failure(self):
        port = free_port()
        dead = free_port()
        self.assertEqual(self.lib.tw_proxy_start_ex(port, 0, b'127.0.0.1', dead), 0)
        with socket.create_connection(('127.0.0.1', port), timeout=5) as client:
            client.sendall(b'\x05\x01\x00')
            self.assertEqual(read_exact(client, 2), b'\x05\x00')
            client.sendall(bytes([5, 1, 0, 1, 127, 0, 0, 1, 0x1F, 0x90]))
            self.assertEqual(read_exact(client, 10)[1], 4)
        self.lib.tw_proxy_stop()

    def test_rejects_unsupported_commands_and_auth(self):
        port = free_port()
        self.assertEqual(self.lib.tw_proxy_start(port, 0), 0)
        with socket.create_connection(('127.0.0.1', port), timeout=3) as client:
            client.sendall(b'\x05\x01\x02')
            self.assertEqual(read_exact(client, 2), b'\x05\xff')
        with socket.create_connection(('127.0.0.1', port), timeout=3) as client:
            client.sendall(b'\x05\x01\x00')
            self.assertEqual(read_exact(client, 2), b'\x05\x00')
            client.sendall(b'\x05\x03\x00\x01')
            self.assertEqual(read_exact(client, 10)[1], 7)

    def test_occupied_port_invalid_port_and_stop_closes_client(self):
        self.assertNotEqual(self.lib.tw_proxy_start(0, 0), 0)
        with socket.socket() as reserved:
            reserved.bind(('127.0.0.1', 0)); reserved.listen()
            self.assertNotEqual(self.lib.tw_proxy_start(reserved.getsockname()[1], 0), 0)
        port = free_port()
        self.assertEqual(self.lib.tw_proxy_start(port, 0), 0)
        self.assertNotEqual(self.lib.tw_proxy_start(free_port(), 0), 0)
        client = socket.create_connection(('127.0.0.1', port), timeout=3)
        client.sendall(b'\x05\x01\x00')
        self.assertEqual(read_exact(client, 2), b'\x05\x00')
        self.lib.tw_proxy_stop()
        client.settimeout(3)
        self.assertEqual(client.recv(1), b'')
        self.assertEqual(self.lib.tw_proxy_running(), 0)
        client.close()


if __name__ == '__main__':
    unittest.main()
