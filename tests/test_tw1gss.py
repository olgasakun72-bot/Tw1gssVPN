import socket
import threading
import unittest

import proxy_check as tw1gss


class SocksTests(unittest.TestCase):
    def test_read_exact_handles_fragmented_data(self):
        a, b = socket.socketpair()
        with a, b:
            b.sendall(b'ab')
            self.assertEqual(tw1gss.read_exact(a, 2), b'ab')
            b.close()
            with self.assertRaises(OSError):
                tw1gss.read_exact(a, 1)

    def test_invalid_url_rejected_without_network(self):
        for url in ('http://example.com', 'https://user:pass@example.com/', 'https:///', 'https://example.com:0/', 'https://bad host/'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                tw1gss.check_https(url)

    def test_socks_remote_dns_and_failure(self):
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        received = []
        def server():
            with listener, listener.accept()[0] as client:
                received.append(tw1gss.read_exact(client, 3))
                client.sendall(b'\x05\x00')
                head = tw1gss.read_exact(client, 5)
                received.append(head + tw1gss.read_exact(client, head[4] + 2))
                client.sendall(b'\x05\x05\x00\x01')
        thread = threading.Thread(target=server)
        thread.start()
        try:
            with self.assertRaisesRegex(OSError, 'код 5'):
                tw1gss.check_https('https://example.com/', proxy_port=port)
        finally:
            thread.join(timeout=2)
        self.assertEqual(received[0], b'\x05\x01\x00')
        self.assertEqual(received[1], b'\x05\x01\x00\x03\x0bexample.com\x01\xbb')

    def test_response_with_invalid_reserved_byte_fails(self):
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        def server():
            with listener, listener.accept()[0] as client:
                tw1gss.read_exact(client, 3)
                client.sendall(b'\x05\x00')
                head = tw1gss.read_exact(client, 5)
                tw1gss.read_exact(client, head[4] + 2)
                client.sendall(b'\x05\x00\x01\x01')
        thread = threading.Thread(target=server)
        thread.start()
        try:
            with self.assertRaises(OSError):
                tw1gss.check_https('https://example.com/', proxy_port=port)
        finally:
            thread.join(timeout=2)


if __name__ == '__main__':
    unittest.main()
