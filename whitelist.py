"""Whitelist ("белые списки") routing and the remote SOCKS5 relay.

Some providers only allow a fixed allowlist of hosts ("белые списки"): local
banks, government portals and work services keep working, while everything
outside the list is dropped, reset or heavily throttled. Whitelist mode keeps
allowlisted destinations on a direct connection and sends every other
destination through a remote SOCKS5 relay — normally a small VPS in another
country that the user owns and adds to the Tw1gss server catalog.

The module has no third-party dependencies and never performs network I/O on
import, so it is safe to unit-test offline.
"""
import asyncio
import ipaddress
import re

DIRECT = 'direct'
RELAY = 'relay'
BLOCK = 'block'

CONNECT_TIMEOUT = 15
MAX_DOMAIN = 255
LOOPBACK = ('localhost', '127.0.0.1', '::1')

_LABEL = re.compile(r'^(?!-)[a-z0-9-]{1,63}(?<!-)$')


class RuleError(ValueError):
    """Raised for an unusable whitelist entry; the caller shows it to a user."""


def normalize_host(host):
    """Lower-case a destination, dropping brackets and a trailing DNS dot."""
    text = str(host or '').strip().lower()
    if text.startswith('[') and text.endswith(']'):
        text = text[1:-1]
    return text.rstrip('.')


def _lookup_key(text):
    """IDNA form used for comparisons; unparsable input is compared as-is."""
    try:
        return text.encode('idna').decode('ascii')
    except UnicodeError:
        return text


def validate_host(host):
    """Return a lower-case ASCII host or raise RuleError.

    Internationalised names are converted with IDNA so the same entry works in
    the UI, in the settings file and in the SOCKS5 greeting we send upstream.
    """
    text = normalize_host(host)
    if not text:
        raise RuleError('Пустое имя сайта')
    try:
        text = text.encode('idna').decode('ascii')
    except UnicodeError:
        raise RuleError('Некорректное имя сайта: ' + host) from None
    if len(text) > MAX_DOMAIN:
        raise RuleError('Слишком длинное имя сайта')
    if not all(_LABEL.match(label) for label in text.split('.')):
        raise RuleError('Некорректное имя сайта: ' + host)
    return text


class HostRules:
    """A set of exact hosts, ``*.example.com`` wildcards and IP networks."""

    def __init__(self, entries=()):
        self.hosts = set()
        self.suffixes = []
        self.networks = []
        for entry in entries or ():
            self.add(entry)

    def add(self, entry):
        text = normalize_host(entry)
        if not text or text.startswith('#'):
            return False
        if text in ('*', '*.*'):
            raise RuleError('Правило «*» не поддерживается: выберите стратегию по умолчанию')
        if text.startswith('*.'):
            suffix = validate_host(text[2:])
            if '.' not in suffix:
                raise RuleError('Шаблон должен указывать домен целиком: *.' + suffix + '.tld')
            if suffix not in self.suffixes:
                self.suffixes.append(suffix)
            return True
        if '/' in text:
            try:
                self.networks.append(ipaddress.ip_network(text, strict=False))
            except ValueError:
                raise RuleError('Некорректная подсеть: ' + entry) from None
            return True
        try:
            self.networks.append(ipaddress.ip_network(text, strict=False))
            return True
        except ValueError:
            pass
        self.hosts.add(validate_host(text))
        return True

    def match(self, host):
        text = _lookup_key(normalize_host(host))
        if text in self.hosts:
            return True
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            address = None
        if address is not None:
            return any(address in network for network in self.networks)
        return any(text == suffix or text.endswith('.' + suffix) for suffix in self.suffixes)

    def __bool__(self):
        return bool(self.hosts or self.suffixes or self.networks)

    def __len__(self):
        return len(self.hosts) + len(self.suffixes) + len(self.networks)


def parse_rules(text):
    """Split a comma/space/newline separated rule list, ignoring junk."""
    if not text:
        return []
    if isinstance(text, (list, tuple, set)):
        return [str(item).strip() for item in text if str(item).strip()]
    return [part for part in re.split(r'[\s,;]+', str(text)) if part]


class WhitelistPolicy:
    """Decide whether a destination goes direct, through the relay or nowhere.

    ``default=RELAY`` is the whitelist-bypass mode: only the allowlist stays
    direct. ``default=DIRECT`` keeps ordinary proxying and merely enforces the
    block list.
    """

    def __init__(self, whitelist=(), blocked=(), default=RELAY, loopback_direct=True):
        if default not in (DIRECT, RELAY):
            raise ValueError('Неизвестное правило по умолчанию')
        # Loopback is always handled locally unless a caller overrides it (the
        # test-suite needs a loopback destination to exercise the relay path).
        self.loopback_direct = loopback_direct
        self.whitelist = whitelist if isinstance(whitelist, HostRules) else HostRules(whitelist)
        self.blocked = blocked if isinstance(blocked, HostRules) else HostRules(blocked)
        self.default = default

    @classmethod
    def from_settings(cls, values):
        """Build a policy from a settings mapping; bad rules are skipped."""
        rules = HostRules()
        for entry in parse_rules(values.get('whitelist_hosts', '')):
            try:
                rules.add(entry)
            except RuleError:
                continue
        blocked = HostRules()
        for entry in parse_rules(values.get('blocked_hosts', '')):
            try:
                blocked.add(entry)
            except RuleError:
                continue
        default = RELAY if values.get('whitelist_enabled') else DIRECT
        return cls(rules, blocked, default)

    @property
    def active(self):
        return self.default == RELAY or bool(self.blocked)

    def route_for(self, host):
        """Return ``direct``, ``relay`` or ``block`` for one destination."""
        text = normalize_host(host)
        if self.loopback_direct and (text in LOOPBACK or text.endswith('.localhost')):
            return DIRECT
        if self.blocked.match(text):
            return BLOCK
        if self.whitelist.match(text):
            return DIRECT
        return self.default

    def describe(self):
        if not self.active:
            return 'Без белых списков'
        if self.default == RELAY:
            return f'Обход белых списков: {len(self.whitelist)} правил напрямую'
        return f'Только блокировка: {len(self.blocked)} правил'


class Upstream:
    """A remote SOCKS5 relay reached without any local DNS lookup.

    Destination names are forwarded to the relay as-is (SOCKS5 ``ATYP=3``), so
    a poisoned or filtered local resolver cannot influence the route.
    """

    def __init__(self, host, port, username=None, password=None, label=''):
        self.host = validate_host(str(host)) if host else ''
        if not self.host:
            raise ValueError('Не указан адрес сервера')
        try:
            self.port = int(port)
        except (TypeError, ValueError):
            raise ValueError('Некорректный порт сервера') from None
        if not 1 <= self.port <= 65535:
            raise ValueError('Порт сервера должен быть от 1 до 65535')
        self.username = (username or '').strip() or None
        self.password = password if self.username else None
        if self.username and len(self.username.encode('utf-8')) > 255:
            raise ValueError('Слишком длинное имя пользователя')
        if self.password is not None and len(self.password.encode('utf-8')) > 255:
            raise ValueError('Слишком длинный пароль')
        self.label = label or ''

    @classmethod
    def from_dict(cls, data):
        """Build from a catalog row (``servers.py`` or a local JSON file)."""
        if not isinstance(data, dict):
            raise ValueError('Сервер должен быть объектом')
        return cls(data.get('host'), data.get('port'), data.get('username'),
                   data.get('password'), label=str(data.get('name') or ''))

    def describe(self):
        auth = self.username + '@' if self.username else ''
        return f'{auth}{self.host}:{self.port}'

    def _request(self, host, port):
        text = normalize_host(host)
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            name = validate_host(text)
            if len(name) > MAX_DOMAIN:
                raise RuleError('Слишком длинное имя сайта') from None
            head = b'\x05\x01\x00\x03' + bytes([len(name)]) + name.encode('ascii')
        else:
            head = (b'\x05\x01\x00\x01' if address.version == 4 else b'\x05\x01\x00\x04') + address.packed
        return head + int(port).to_bytes(2, 'big')

    async def open(self, host, port, timeout=CONNECT_TIMEOUT, over=None):
        """Connect through the relay and return an ``(reader, writer)`` pair.

        ``over`` is an already tunnelled ``(reader, writer)`` pair from the
        previous hop. In that case the SOCKS5 greeting is spoken through the
        tunnel instead of opening a new local TCP connection, which is how a
        multi-country chain is assembled.
        """
        if not 1 <= int(port) <= 65535:
            raise ValueError('Некорректный порт назначения')
        if over is None:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), timeout)
        else:
            reader, writer = over
        try:
            methods = b'\x00\x02' if self.username else b'\x00'
            writer.write(b'\x05' + bytes([len(methods)]) + methods)
            await writer.drain()
            head = await asyncio.wait_for(reader.readexactly(2), timeout)
            if head[0:1] != b'\x05':
                raise OSError('Сервер ответил не по SOCKS5')
            if head[1] == 0xFF:
                raise OSError('Сервер отклонил способы входа')
            if head[1] == 0x02:
                if not self.username:
                    raise OSError('Сервер требует логин и пароль')
                user = self.username.encode('utf-8')
                password = (self.password or '').encode('utf-8')
                writer.write(b'\x01' + bytes([len(user)]) + user + bytes([len(password)]) + password)
                await writer.drain()
                status = await asyncio.wait_for(reader.readexactly(2), timeout)
                if status[1] != 0:
                    raise OSError('Сервер отклонил логин или пароль')
            elif head[1] != 0x00:
                raise OSError('Сервер выбрал неподдерживаемый способ входа')
            writer.write(self._request(host, port))
            await writer.drain()
            reply = await asyncio.wait_for(reader.readexactly(4), timeout)
            if reply[0:1] != b'\x05' or reply[1] != 0:
                raise OSError(f'Сервер не смог подключиться (код {reply[1]})')
            await _read_bound(reader, reply[3], timeout)
            return reader, writer
        except BaseException:
            writer.close()
            raise


async def _read_bound(reader, atyp, timeout):
    """Skip the BND.ADDR/BND.PORT part of a SOCKS5 reply."""
    if atyp == 1:
        size = 4 + 2
    elif atyp == 4:
        size = 16 + 2
    elif atyp == 3:
        length = await asyncio.wait_for(reader.readexactly(1), timeout)
        size = length[0] + 2
    else:
        raise OSError('Некорректный ответ SOCKS5')
    await asyncio.wait_for(reader.readexactly(size), timeout)


def relay_host(host, policy, upstream):
    """Convenience helper used by the UI and tests: route label for a host."""
    route = policy.route_for(host) if policy else DIRECT
    if route == RELAY and not upstream:
        return BLOCK
    return route
