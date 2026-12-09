"""Local SOCKS5 TCP proxy with whitelist routing and experimental TCP/TLS shaping.

A destination is handled in one of three ways:

* ``direct`` — an ordinary connection, as before;
* ``relay``  — the connection is opened through a remote SOCKS5 relay server
  (``whitelist.Upstream``), which is what makes servers in other countries work;
* ``block``  — the request is refused locally.

The shaping strategies (TCP/TLS splitting) apply to the first client bytes in
every mode, so a relayed server behaves the same as a direct one.
"""
import asyncio
import errno
import socket
import threading
import time

from udp_relay import UDPAssociation
from whitelist import BLOCK, DIRECT, RELAY, WhitelistPolicy

HOST = '127.0.0.1'
PROFILES = {
    'Без обхода': (False, False),
    'TCP: разделение': (True, False),
    'TLS: разделение записи': (False, True),
    'TCP + TLS': (True, True),
}
HANDSHAKE_TIMEOUT = 10
CONNECT_TIMEOUT = 8        # one attempt is fast; a retry below covers flakes
CHAIN_TIMEOUT = 12
TLS_BUFFER_TIMEOUT = 2
MAX_TLS_RECORD = 18432
MAX_CLIENTS = 128
DNS_TTL = 60.0             # cached lookups repeat instantly for parallel tabs
HAPPY_EYEBALLS_DELAY = 0.2 # stagger competing addresses (IPv6 first, IPv4 next)
KEEPALIVE_INTERVAL = 25.0  # keep the relay path warm: no setup cost on click
SOCKET_BUFFER = 262144     # fat TCP windows survive high-latency relays


class DnsCache:
    """Small async DNS cache: one lookup feeds every connection to a host."""

    def __init__(self, ttl=DNS_TTL):
        self.ttl = ttl
        self._entries = {}
        self._lock = threading.Lock()

    def get(self, host):
        with self._lock:
            entry = self._entries.get(host)
            if entry and time.monotonic() - entry[1] < self.ttl:
                return entry[0]
            return None

    def put(self, host, addresses):
        with self._lock:
            now = time.monotonic()
            self._entries[host] = (addresses, now)
            if len(self._entries) > 512:
                stale = [key for key, (_, seen) in self._entries.items()
                         if now - seen >= self.ttl]
                for key in stale:
                    self._entries.pop(key, None)

    async def resolve(self, host, port):
        cached = self.get(host)
        if cached:
            return cached
        loop = asyncio.get_running_loop()
        infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        addresses = [(family, sockaddr) for family, _, _, _, sockaddr in infos]
        if not addresses:
            raise OSError('DNS не вернул адресов')
        self.put(host, addresses)
        return addresses


def split_tls_record(data):
    """Split an initial TLS handshake record after its first payload byte.

    Only a complete, plausible ClientHello record is rewritten. The handshake
    bytes themselves remain untouched; any bytes after the record are preserved.
    """
    if len(data) < 7 or data[0] != 22 or data[1] != 3 or data[5] != 1:
        return None
    size = int.from_bytes(data[3:5], 'big')
    if size < 2 or size > MAX_TLS_RECORD or len(data) < 5 + size:
        return None
    prefix = data[:3]
    return (prefix + b'\x00\x01' + data[5:6],
            prefix + (size - 1).to_bytes(2, 'big') + data[6:5 + size] + data[5 + size:])


async def initial_data(reader, tls_split):
    """Buffer at most one TLS record; forward incomplete input on timeout."""
    data = await reader.read(65536)
    if not tls_split or not data or data[0] != 22:
        return data
    try:
        while len(data) < 5:
            more = await asyncio.wait_for(reader.read(5 - len(data)), TLS_BUFFER_TIMEOUT)
            if not more:
                return data
            data += more
        size = int.from_bytes(data[3:5], 'big')
        if data[1] != 3 or size < 2 or size > MAX_TLS_RECORD:
            return data
        target = 5 + size
        while len(data) < target:
            more = await asyncio.wait_for(reader.read(target - len(data)), TLS_BUFFER_TIMEOUT)
            if not more:
                break
            data += more
    except asyncio.TimeoutError:
        pass
    return data


async def write_first(writer, data, tcp_split, tls_split):
    fragments = split_tls_record(data) if tls_split else None
    if fragments is None:
        fragments = (data,)
    if tcp_split and len(fragments[0]) > 1:
        fragments = (fragments[0][:1], fragments[0][1:]) + fragments[1:]
    for i, fragment in enumerate(fragments):
        if fragment:
            writer.write(fragment)
            await writer.drain()
        if i < len(fragments) - 1:
            # A short pause and TCP_NODELAY encourage separate segments, but the
            # operating system and network are free to merge/resegment them.
            await asyncio.sleep(0.01)


async def relay(reader, writer, profile=None, counter=None):
    first = True
    try:
        while True:
            if first and profile:
                data = await initial_data(reader, profile[1])
            else:
                data = await reader.read(65536)
            if not data:
                if writer.can_write_eof():
                    writer.write_eof()
                    await writer.drain()
                return
            if first and profile:
                await write_first(writer, data, *profile)
            else:
                writer.write(data)
                await writer.drain()
            if counter is not None:
                counter(len(data))
            first = False
    except (ConnectionError, OSError):
        writer.close()


async def read_address(reader, atyp):
    if atyp == 1:
        return socket.inet_ntop(socket.AF_INET, await reader.readexactly(4))
    if atyp == 4:
        return socket.inet_ntop(socket.AF_INET6, await reader.readexactly(16))
    if atyp == 3:
        length = (await reader.readexactly(1))[0]
        if not length:
            raise ValueError('Empty domain')
        name = await reader.readexactly(length)
        # SOCKS domains are DNS names encoded as ASCII/IDNA.
        host = name.decode('ascii')
        if any(c.isspace() or ord(c) < 33 or ord(c) == 127 for c in host):
            raise ValueError('Invalid domain')
        return host
    raise ValueError('Unsupported address type')


def reply(code):
    return b'\x05' + bytes([code]) + b'\x00\x01\x00\x00\x00\x00\x00\x00'


def error_code(exc):
    # 2 = connection not allowed by ruleset (used for blocked destinations).
    if isinstance(exc, PermissionError):
        return 2
    code = getattr(exc, 'errno', None)
    if code in (errno.ECONNREFUSED, 10061):
        return 5
    if code in (errno.ENETUNREACH, 10051):
        return 3
    if code in (errno.EHOSTUNREACH, 10065) or isinstance(exc, socket.gaierror):
        return 4
    return 1


async def open_direct(host, port, timeout, dns_cache=None):
    """Open one TCP connection as fast as the network allows.

    Two things make the first request (ChatGPT, a call) feel instant:
    * resolved addresses are cached, so parallel browser tabs skip DNS;
    * every resolved address races in parallel — a dead IPv6 route can no
      longer stall a working IPv4 one (the classic "waits, then times out").
    """
    if dns_cache is not None:
        addresses = await dns_cache.resolve(host, port)
    else:
        loop = asyncio.get_running_loop()
        infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        addresses = [(family, sockaddr) for family, _, _, _, sockaddr in infos]

    deadline = time.monotonic() + timeout
    errors = []

    async def attempt(family, sockaddr, delay):
        if delay > 0:
            await asyncio.sleep(delay)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise asyncio.TimeoutError()
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(sockaddr[0], sockaddr[1], family=family), remaining)
        return reader, writer

    tasks = [asyncio.ensure_future(attempt(family, sockaddr,
                                           index * HAPPY_EYEBALLS_DELAY))
             for index, (family, sockaddr) in enumerate(addresses)]
    pending = set(tasks)
    try:
        while pending:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                try:
                    connection = task.result()
                except (OSError, asyncio.TimeoutError) as exc:
                    errors.append(exc)
                    continue
                for loser in pending:
                    loser.cancel()
                for loser in pending:
                    try:
                        await loser
                    except (asyncio.CancelledError, OSError, asyncio.TimeoutError):
                        pass
                return connection
    finally:
        for task in pending:
            task.cancel()
    if errors:
        raise errors[-1]
    raise OSError('Нет адресов для подключения')


class ProxyServer:
    """Runs an asyncio proxy in a background thread; safe to stop repeatedly.

    ``policy`` is a :class:`whitelist.WhitelistPolicy`. ``upstream`` is the
    first relay in the chain, ``chain`` optionally adds more hops: traffic then
    travels user → relay 1 → relay 2 → … → destination, which is what lets a
    server in another country pull traffic through a second country.
    """
    def __init__(self, port, profile='TCP: разделение', policy=None, upstream=None, chain=None,
                 connect_timeout=CONNECT_TIMEOUT, dns_cache=True, keepalive=True):
        if profile not in PROFILES:
            raise ValueError('Неизвестная стратегия')
        if not isinstance(port, int) or not 0 <= port <= 65535:
            raise ValueError('Некорректный порт')
        self.port = port
        self.profile = PROFILES[profile]
        self.policy = policy or WhitelistPolicy(default=DIRECT)
        self.chain = list(chain or ())
        if upstream is not None:
            self.chain.insert(0, upstream)
        self.connect_timeout = connect_timeout
        self.dns_cache = DnsCache() if dns_cache else None
        self.keepalive_enabled = bool(keepalive)
        self.keepalive_thread = None
        self.relay_failures = 0
        self.relay_successes = 0
        # Counters read by the interface to show live throughput; they never
        # record destinations or content, only a byte total.
        self.bytes_sent = 0
        self.bytes_received = 0
        self.thread = None
        self.loop = None
        self.stop_event = None
        self.started = threading.Event()
        self.stop_requested = threading.Event()
        self.error = None
        self.tasks = set()

    def start(self):
        if self.thread is not None:
            raise RuntimeError('Прокси уже запускался')
        self.thread = threading.Thread(target=self._run, name='tw1gss-proxy', daemon=True)
        self.thread.start()
        if not self.started.wait(5):
            self.stop()
            raise TimeoutError('Не удалось запустить прокси вовремя')
        if self.error is not None:
            self.thread.join(timeout=2)
            raise self.error
        return self.port

    def _run(self):
        try:
            asyncio.run(self._serve())
        except Exception as exc:
            self.error = exc
        finally:
            self.started.set()

    async def _serve(self):
        self.loop = asyncio.get_running_loop()
        self.stop_event = asyncio.Event()
        # Bind once, without a separate port probe. On Windows exclusive use
        # prevents another process from binding to the same local endpoint.
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((HOST, self.port))
            listener.listen(socket.SOMAXCONN)
            listener.setblocking(False)
            server = await asyncio.start_server(self._client, sock=listener)
        except BaseException:
            listener.close()
            raise
        self.port = server.sockets[0].getsockname()[1]
        self.started.set()
        if self.stop_requested.is_set():
            self.stop_event.set()
        if self.keepalive_enabled and self.chain:
            self.keepalive_thread = threading.Thread(
                target=self._keepalive_loop, name='tw1gss-keepalive', daemon=True)
            self.keepalive_thread.start()
        try:
            await self.stop_event.wait()
        finally:
            server.close()
            await server.wait_closed()
            tasks = list(self.tasks)
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

    def stop(self):
        self.stop_requested.set()
        if self.loop and self.stop_event and not self.loop.is_closed():
            try:
                self.loop.call_soon_threadsafe(self.stop_event.set)
            except RuntimeError:
                pass
        thread = self.thread
        # The thread may not have been started yet when a connection is
        # cancelled immediately; joining that would raise, so skip it.
        if thread and thread is not threading.current_thread() and thread.ident is not None:
            thread.join(timeout=3)

    def is_alive(self):
        return bool(self.thread and self.thread.is_alive())

    def _keepalive_loop(self):
        """Keep the relay path warm in the background.

        A short session through the chain every ~25 seconds keeps NAT mappings
        and relay-side DNS fresh, so the first real request (ChatGPT, a call)
        does not pay the full setup cost — and a dead relay is noticed early.
        """
        while not self.stop_requested.is_set():
            for upstream in list(self.chain):
                if self.stop_requested.is_set():
                    return
                try:
                    loop = self.loop
                    if loop is None or loop.is_closed():
                        return
                    future = asyncio.run_coroutine_threadsafe(
                        self._warm_connection(upstream), loop)
                    future.result(timeout=CHAIN_TIMEOUT)
                except Exception:
                    pass                 # background warmth, not a user failure
            if self.stop_requested.wait(KEEPALIVE_INTERVAL):
                return

    async def _warm_connection(self, upstream):
        """One short-lived session through the chain to its own SOCKS port."""
        stream = await asyncio.wait_for(upstream.open(upstream.host, upstream.port), CHAIN_TIMEOUT)
        _reader, writer = stream
        try:
            writer.close()
            await writer.wait_closed()
        except (OSError, ConnectionError):
            pass

    async def _client(self, client_reader, client_writer):
        task = asyncio.current_task()
        self.tasks.add(task)
        remote_writer = None
        association = None
        try:
            if len(self.tasks) > MAX_CLIENTS:
                return
            remote_reader, remote_writer = await asyncio.wait_for(
                self._handshake(client_reader, client_writer), HANDSHAKE_TIMEOUT + CONNECT_TIMEOUT)
            if isinstance(remote_writer, UDPAssociation):
                association, remote_writer = remote_writer, None
                # The association is valid only while its SOCKS TCP control channel is open.
                while await client_reader.read(4096):
                    pass
                return
            if remote_writer is None:
                return
            sock = remote_writer.get_extra_info('socket')
            if sock:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, SOCKET_BUFFER)
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SOCKET_BUFFER)
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                    for option, value in (('TCP_KEEPIDLE', 30), ('TCP_KEEPINTVL', 10),
                                          ('TCP_KEEPCNT', 3)):
                        number = getattr(socket, option, None)
                        if number is not None:
                            sock.setsockopt(socket.IPPROTO_TCP, number, value)
                except OSError:
                    pass
            await asyncio.gather(relay(client_reader, remote_writer, self.profile, self.count_sent),
                                 relay(remote_reader, client_writer, None, self.count_received))
        except (OSError, ValueError, UnicodeError, asyncio.IncompleteReadError, asyncio.TimeoutError):
            pass
        finally:
            if association:
                association.close()
            if remote_writer:
                remote_writer.close()
            client_writer.close()
            for writer in (remote_writer, client_writer):
                if writer:
                    try:
                        await writer.wait_closed()
                    except (OSError, ConnectionError):
                        pass
            self.tasks.discard(task)

    def count_sent(self, amount):
        self.bytes_sent += amount

    def count_received(self, amount):
        self.bytes_received += amount

    async def _connect(self, host, port):
        """Route one destination direct, through the relay chain, or not at all."""
        route = self.policy.route_for(host)
        if route == BLOCK:
            raise PermissionError('Назначение заблокировано правилом')
        if route == RELAY:
            if not self.chain:
                raise OSError('Включён обход белых списков, но сервер не выбран')
            last_error = None
            for _attempt in range(2):      # one quick retry: flakes cost no clicks
                try:
                    return await asyncio.wait_for(self._open_chain(host, port), CHAIN_TIMEOUT)
                except (OSError, ValueError) as exc:
                    last_error = exc
            self.relay_failures += 1     # one failed connection counts once
            raise last_error
        # Whitelisted and ordinary destinations always stay direct.
        return await open_direct(host, port, self.connect_timeout, self.dns_cache)

    async def _open_chain(self, host, port):
        """Open the destination through the relay chain.

        Each hop receives the destination domain (SOCKS5 ``ATYP=3``), so DNS for
        the visited site is resolved by the relay, not by the local machine.
        Multi-hop chains are applied in order; the last relay makes the final
        connection.
        """
        stream = None
        for index, upstream in enumerate(self.chain):
            next_hop = self.chain[index + 1] if index + 1 < len(self.chain) else None
            target, target_port = (next_hop.host, next_hop.port) if next_hop else (host, port)
            stream = await upstream.open(target, target_port, over=stream)
        self.relay_successes += 1
        return stream

    async def _handshake(self, reader, writer):
        greeting = await asyncio.wait_for(reader.readexactly(2), HANDSHAKE_TIMEOUT)
        if greeting[0] != 5 or not greeting[1]:
            return None, None
        methods = await asyncio.wait_for(reader.readexactly(greeting[1]), HANDSHAKE_TIMEOUT)
        if 0 not in methods:
            writer.write(b'\x05\xff')
            await writer.drain()
            return None, None
        writer.write(b'\x05\x00')
        await writer.drain()
        head = await asyncio.wait_for(reader.readexactly(4), HANDSHAKE_TIMEOUT)
        if head[0] != 5 or head[2] != 0:
            writer.write(reply(1))
            await writer.drain()
            return None, None
        if head[1] not in (1, 3):
            writer.write(reply(7))  # BIND is not supported
            await writer.drain()
            return None, None
        try:
            host = await asyncio.wait_for(read_address(reader, head[3]), HANDSHAKE_TIMEOUT)
            port = int.from_bytes(await asyncio.wait_for(reader.readexactly(2), HANDSHAKE_TIMEOUT), 'big')
            if head[1] == 1 and not port:
                raise ValueError('Invalid port')
        except ValueError:
            writer.write(reply(8))
            await writer.drain()
            return None, None
        if head[1] == 3:
            peer = writer.get_extra_info('peername')
            if not peer or host not in ('0.0.0.0', peer[0]):
                writer.write(reply(2))
                await writer.drain()
                return None, None
            try:
                association = await UDPAssociation.create(peer[0], port)
            except OSError as exc:
                writer.write(reply(error_code(exc)))
                await writer.drain()
                return None, None
            try:
                bound = association.inbound.get_extra_info('sockname')
                writer.write(b'\x05\x00\x00\x01' + socket.inet_aton(bound[0]) + bound[1].to_bytes(2, 'big'))
                await writer.drain()
            except BaseException:
                association.close()
                raise
            return None, association
        try:
            remote_reader, remote_writer = await self._connect(host, port)
        except (OSError, asyncio.TimeoutError) as exc:
            writer.write(reply(error_code(exc)))
            await writer.drain()
            return None, None
        try:
            writer.write(reply(0))
            await writer.drain()
        except BaseException:
            remote_writer.close()
            raise
        return remote_reader, remote_writer
