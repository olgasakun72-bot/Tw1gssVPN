import socket
import threading
import time
import unittest

from engine import ProxyServer
from udp_relay import parse_datagram


def read_exact(sock, length):
    data = b''
    while len(data) < length:
        part = sock.recv(length - len(data))
        if not part:
            raise OSError('connection closed')
        data += part
    return data


def associate(proxy, port=0, host=b'\x00\x00\x00\x00'):
    tcp = socket.create_connection(('127.0.0.1', proxy.port), timeout=3)
    tcp.sendall(b'\x05\x01\x00')
    assert read_exact(tcp, 2) == b'\x05\x00'
    tcp.sendall(b'\x05\x03\x00\x01' + host + port.to_bytes(2, 'big'))
    response = read_exact(tcp, 10)
    return tcp, response, (socket.inet_ntoa(response[4:8]), int.from_bytes(response[8:10], 'big'))


def packet(target_port, payload=b'hi', domain=False):
    addr = b'\x03\x09localhost' if domain else b'\x01\x7f\x00\x00\x01'
    return b'\0\0\0' + addr + target_port.to_bytes(2, 'big') + payload


class UDPTests(unittest.TestCase):
    def test_parse_rejects_fragments_short_bad_and_ipv6(self):
        for data in (b'', b'\0\0\x01\x01' + bytes(6), b'\0\0\0\x04' + bytes(18),
                     b'\0\0\0\x03\x03x', b'\0\0\0\x01' + bytes(6)):
            self.assertIsNone(parse_datagram(data))
        self.assertEqual(parse_datagram(packet(1234)), ('127.0.0.1', 1234, b'hi'))
        self.assertEqual(parse_datagram(packet(1234, domain=True)), ('localhost', 1234, b'hi'))

    def test_end_to_end_ipv4_domain_port_pinning_and_close(self):
        target = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        target.bind(('127.0.0.1', 0))
        target.settimeout(3)
        port = target.getsockname()[1]
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client.bind(('127.0.0.1', 0))
        client.settimeout(3)
        other = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        other.bind(('127.0.0.1', 0))
        other.settimeout(.3)
        proxy = ProxyServer(0)
        proxy.start()
        tcp = None
        try:
            tcp, response, relay = associate(proxy, client.getsockname()[1])
            self.assertEqual(response[1], 0)
            other.sendto(packet(port), relay)
            other.settimeout(.2)
            with self.assertRaises(socket.timeout):
                target.settimeout(.2)
                target.recvfrom(100)
            target.settimeout(3)
            for domain in (False, True):
                client.sendto(packet(port, b'hello', domain), relay)
                data, source = target.recvfrom(100)
                self.assertEqual(data, b'hello')
                target.sendto(b'world', source)
                response, _ = client.recvfrom(100)
                self.assertEqual(response, packet(port, b'world'))
            tcp.close()
            tcp = None
            time.sleep(.15)
            client.sendto(packet(port), relay)
            target.settimeout(.4)
            with self.assertRaises(socket.timeout):
                target.recvfrom(100)
        finally:
            if tcp:
                tcp.close()
            proxy.stop()
            target.close()
            client.close()
            other.close()

    def test_unspecified_port_pins_first_valid_client_and_stop_closes_control(self):
        proxy = ProxyServer(0)
        proxy.start()
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        target = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        target.bind(('127.0.0.1', 0))
        target.settimeout(2)
        tcp = None
        try:
            tcp, response, relay = associate(proxy)
            self.assertEqual(response[1], 0)
            client.sendto(packet(target.getsockname()[1], b'first'), relay)
            data, _ = target.recvfrom(30)
            self.assertEqual(data, b'first')
            proxy.stop()
            tcp.settimeout(2)
            self.assertEqual(tcp.recv(1), b'')
        finally:
            if tcp:
                tcp.close()
            proxy.stop()
            client.close()
            target.close()

    def test_nonlocal_client_address_rejected(self):
        proxy = ProxyServer(0)
        proxy.start()
        try:
            tcp, response, _ = associate(proxy, host=b'\x08\x08\x08\x08')
            tcp.close()
            self.assertEqual(response[1], 2)
        finally:
            proxy.stop()


if __name__ == '__main__':
    unittest.main()
