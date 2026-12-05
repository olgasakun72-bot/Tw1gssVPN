"""Server catalog: remote relays for other countries.

The catalog is a plain list of relay endpoints that the app can use as the
first (or only) hop for whitelist bypass. Two sources are supported and both are
optional:

1. **A catalog URL** — any HTTPS endpoint that returns a JSON array of rows, for
   example a Supabase table exposed through PostgREST
   (``https://<ref>.supabase.co/rest/v1/tw1gss_servers?select=...``). The app only
   ever reads; it never writes to the catalog.
2. **A local file** — ``servers.json`` next to the settings file, so a user can
   add their own VPS without any account.

Rows look like this (unknown keys are ignored, unknown rows are skipped):

.. code-block:: json

    {"name": "DE-1", "country": "DE", "city": "Frankfurt",
     "host": "de1.example.net", "port": 1080,
     "username": null, "password": null, "protocol": "socks5"}

Nothing here touches the network at import time and no dependency is required.
"""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from settings import settings_path
from whitelist import Upstream, normalize_host

FETCH_TIMEOUT = 8
MAX_BYTES = 512 * 1024
MAX_SERVERS = 200
PROTOCOLS = ('socks5',)


def local_catalog_path():
    return settings_path().with_name('servers.json')


class Server:
    """One catalog row; unknown fields are kept so the UI can show them."""

    def __init__(self, data):
        if not isinstance(data, dict):
            raise ValueError('Строка каталога должна быть объектом')
        host = normalize_host(data.get('host'))
        if not host:
            raise ValueError('У сервера нет адреса')
        self.host = host
        self.port = int(data.get('port') or 1080)
        self.name = ' '.join(str(data.get('name') or host).split())[:60]
        self.country = ' '.join(str(data.get('country') or '').split())[:40]
        self.city = ' '.join(str(data.get('city') or '').split())[:40]
        self.protocol = str(data.get('protocol') or 'socks5').lower()
        self.username = data.get('username') or None
        self.password = data.get('password') or None
        self.enabled = data.get('enabled', True) is not False
        self.extra = {k: v for k, v in data.items()
                      if k not in ('host', 'port', 'name', 'country', 'city',
                                   'protocol', 'username', 'password', 'enabled')}

    @property
    def key(self):
        return f'{self.host}:{self.port}'

    def label(self):
        place = ', '.join(part for part in (self.country, self.city) if part)
        return f'{self.name} · {place}' if place else self.name

    def describe(self):
        return f'{self.name}  {self.country}  {self.host}:{self.port}'.strip()

    def to_upstream(self):
        if self.protocol not in PROTOCOLS:
            raise ValueError('Неподдерживаемый протокол: ' + self.protocol)
        return Upstream(self.host, self.port, self.username, self.password, label=self.name)

    def to_dict(self):
        return {'name': self.name, 'country': self.country, 'city': self.city,
                'host': self.host, 'port': self.port, 'protocol': self.protocol}


def parse_catalog(payload):
    """Turn a JSON document (list or PostgREST list) into validated servers."""
    if isinstance(payload, dict):
        payload = payload.get('servers') or payload.get('items') or []
    if not isinstance(payload, list):
        return []
    servers = []
    seen = set()
    for row in payload[:MAX_SERVERS]:
        try:
            server = Server(row)
        except (ValueError, TypeError):
            continue
        if not server.enabled or server.key in seen:
            continue
        seen.add(server.key)
        servers.append(server)
    return servers


def load_local(path=None):
    path = Path(path or local_catalog_path())
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError, UnicodeError):
        return []
    return parse_catalog(data)


def save_local(servers, path=None):
    """Write the local file atomically; used when the user edits the list."""
    path = Path(path or local_catalog_path())
    rows = [s.to_dict() if isinstance(s, Server) else dict(s) for s in servers]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    try:
        temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return path


def split_key(url):
    """Pull a Supabase ``apikey``/``key`` out of a catalog URL.

    PostgREST needs the project's *publishable* key on every request. Users paste
    it into the URL because that is the one string they copy from Supabase, so we
    lift it into a header and keep it out of logs and the saved settings.
    Returns ``(clean_url, api_key)``.
    """
    parts = urllib.parse.urlsplit(str(url or '').strip())
    if not parts.query:
        return str(url or '').strip(), None
    pairs = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    key = None
    kept = []
    for name, value in pairs:
        if name.lower() in ('apikey', 'key') and value and key is None:
            key = value
        else:
            kept.append((name, value))
    clean = urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                     urllib.parse.urlencode(kept), ''))
    return clean, key


def fetch(url, timeout=FETCH_TIMEOUT):
    """Download and parse a catalog URL.

    Only HTTPS is accepted: a catalog over plain HTTP could be rewritten by the
    very network the whitelist mode is trying to escape. The response is capped
    so a hostile or broken endpoint cannot exhaust memory.
    """
    text = str(url or '').strip()
    if not text:
        return []
    clean, api_key = split_key(text)
    if not clean.lower().startswith('https://'):
        raise ValueError('Каталог серверов должен быть https:// адресом')
    headers = {'Accept': 'application/json', 'User-Agent': 'Tw1gss/1.0 catalog'}
    if api_key:
        headers['apikey'] = api_key
        headers['Authorization'] = f'Bearer {api_key}'
    request = urllib.request.Request(clean, headers=headers)
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            if response.status != 200:
                raise OSError(f'Каталог ответил кодом {response.status}')
            raw = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        hint = ' — проверьте ключ apikey и политику RLS' if exc.code in (401, 403) else ''
        raise OSError(f'Каталог недоступен: HTTP {exc.code}{hint}') from None
    except urllib.error.URLError as exc:
        raise OSError(f'Не удалось получить каталог: {exc.reason}') from None
    if len(raw) > MAX_BYTES:
        raise ValueError('Каталог слишком большой')
    try:
        payload = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeError):
        raise ValueError('Каталог вернул не JSON') from None
    return parse_catalog(payload)


def find(servers, key):
    """Look up a server by ``host:port`` or by name."""
    wanted = str(key or '').strip().lower()
    if not wanted:
        return None
    for server in servers:
        if server.key.lower() == wanted or server.name.lower() == wanted:
            return server
    return None
