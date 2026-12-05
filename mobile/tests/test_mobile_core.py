"""Native mobile SOCKS core: real loopback TCP/TLS, no external services."""
import ctypes
import http.server
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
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
