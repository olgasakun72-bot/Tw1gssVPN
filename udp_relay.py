"""SOCKS5 UDP ASSOCIATE relay, restricted to a local IPv4 client.

No UDP fragmentation or IPv6 destinations; domains use the system IPv4 resolver.
A separate outbound socket prevents public peers reaching the client-facing socket.
"""
import asyncio
import socket
import time

MAX_PENDING = 32
MAX_PEERS = 128
PEER_TTL = 120
MAX_PAYLOAD = 65507 - 10


def parse_datagram(data):
    if len(data) < 4 or data[:3] != b'\0\0\0':
        return None  # bad RSV or nonzero FRAG (fragmentation unsupported)
    atyp = data[3]
    if atyp == 1:
        if len(data) < 10:
            return None
        host = socket.inet_ntoa(data[4:8])
        offset = 8
    elif atyp == 3:
        if len(data) < 5 or not data[4] or len(data) < 7 + data[4]:
            return None
        try:
            host = data[5:5 + data[4]].decode('ascii')
        except UnicodeDecodeError:
            return None
        if any(c.isspace() or ord(c) < 33 or ord(c) == 127 for c in host):
            return None
        offset = 5 + data[4]
    else:
        return None
    port = int.from_bytes(data[offset:offset + 2], 'big')
    payload = data[offset + 2:]
    if not port or len(payload) > MAX_PAYLOAD:
        return None
    return host, port, payload


class Inbound(asyncio.DatagramProtocol):
    def __init__(self, association):
        self.association = association

    def datagram_received(self, data, addr):
        association = self.association
        if association.closed or addr[0] != association.client_ip or (association.client_port and addr[1] != association.client_port):
            return
        request = parse_datagram(data)
        if request is None or len(association.pending) >= MAX_PENDING:
            return
        if not association.client_port:
            association.client_port = addr[1]
        task = asyncio.create_task(association.send(*request))
        association.pending.add(task)
        task.add_done_callback(association.pending.discard)


class Outbound(asyncio.DatagramProtocol):
    def __init__(self, association):
        self.association = association

    def datagram_received(self, data, addr):
        a = self.association
        expires = a.peers.get(addr, 0)
        if expires < time.monotonic() or not a.client_port or len(data) > MAX_PAYLOAD:
            return
        header = b'\0\0\0\x01' + socket.inet_aton(addr[0]) + addr[1].to_bytes(2, 'big')
        a.inbound.sendto(header + data, (a.client_ip, a.client_port))


class UDPAssociation:
    def __init__(self, client_ip, client_port):
        self.client_ip = client_ip
        self.client_port = client_port
        self.inbound = None
        self.outbound = None
        self.peers = {}
        self.pending = set()
        self.closed = False

    @classmethod
    async def create(cls, client_ip, client_port):
        a = cls(client_ip, client_port)
        loop = asyncio.get_running_loop()
        try:
            a.inbound, _ = await loop.create_datagram_endpoint(lambda: Inbound(a), local_addr=('127.0.0.1', 0), family=socket.AF_INET)
            a.outbound, _ = await loop.create_datagram_endpoint(lambda: Outbound(a), local_addr=('0.0.0.0', 0), family=socket.AF_INET)
        except BaseException:
            a.close()
            raise
        return a

    async def send(self, host, port, payload):
        try:
            results = await asyncio.get_running_loop().getaddrinfo(host, port, family=socket.AF_INET, type=socket.SOCK_DGRAM)
            if self.closed or not results:
                return
            addr = results[0][4][:2]
            now = time.monotonic()
            self.peers = {key: expiry for key, expiry in self.peers.items() if expiry >= now}
            if addr not in self.peers and len(self.peers) >= MAX_PEERS:
                return
            self.peers[addr] = now + PEER_TTL
            self.outbound.sendto(payload, addr)
        except (OSError, UnicodeError, ValueError):
            pass

    def close(self):
        self.closed = True
        for task in tuple(self.pending):
            task.cancel()
        if self.inbound:
            self.inbound.close()
        if self.outbound:
            self.outbound.close()
