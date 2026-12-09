"""Local application settings, with no third-party dependencies."""
import json
import os
from pathlib import Path

DEFAULTS = {
    'port': '1080',
    'preset': 'TCP: разделение',
    'url': 'https://example.com/',
    'language': 'ru',
    # Whitelist ("белые списки") routing: all non-allowlisted traffic is sent
    # through the selected relay, allowlisted hosts stay direct.
    'whitelist_enabled': False,
    'whitelist_hosts': '',
    'blocked_hosts': '',
    'server': '',
    'chain': '',
    # Optional HTTPS endpoint that returns the server catalog as JSON.
    'catalog_url': '',
    'catalog_seen': False,
    # Connection tuning: the relay is kept warm so the first request (ChatGPT,
    # a video call) does not pay the whole setup cost on click.
    'connect_timeout': '8',
    'keepalive': True,
    'dns_cache': True,
    'auto_connect': False,
    'auto_fastest': False,
}

BOOL_KEYS = ('whitelist_enabled', 'catalog_seen', 'keepalive', 'dns_cache',
             'auto_connect', 'auto_fastest')

# Catalogue published for the test VPN relays. Queried anonymously through
# PostgREST with the project's publishable key kept in the query string; the app
# moves it into a header, so it never reaches a footer or a log line.
DEFAULT_CATALOG = (
    'https://zixqwqfzvsyodxuarbpv.supabase.co/rest/v1/tw1gss_servers'
    '?select=name,country,city,host,port,protocol,kind'
    '&enabled=eq.true&order=country'
    '&apikey=sb_publishable_KQZNIIGh0jsiiK1ZtPYNIA_Gx1Ckkok'
)


def settings_path():
    base = os.environ.get('APPDATA') or os.environ.get('XDG_CONFIG_HOME')
    if not base:
        base = str(Path.home() / '.config')
    return Path(base) / 'Tw1gssDPI' / 'settings.json'


def parse_port(value):
    text = str(value).strip()
    if not text.isascii() or not text.isdecimal():
        raise ValueError('Порт должен быть числом от 1 до 65535.')
    port = int(text)
    if not 1 <= port <= 65535:
        raise ValueError('Порт должен быть числом от 1 до 65535.')
    return port


MIN_TIMEOUT, MAX_TIMEOUT = 3, 30


def parse_timeout(value):
    """Connect timeout in seconds: an integer between 3 and 30."""
    text = str(value).strip()
    if not text.isascii() or not text.isdecimal():
        raise ValueError('Таймаут должен быть числом от 3 до 30 секунд.')
    seconds = int(text)
    if not MIN_TIMEOUT <= seconds <= MAX_TIMEOUT:
        raise ValueError('Таймаут должен быть числом от 3 до 30 секунд.')
    return seconds


MAX_LIST = 4000


def _clean_list(value):
    text = ' '.join(str(value or '').replace(',', ' ').replace(';', ' ').split())
    return text[:MAX_LIST]


def _clean_label(value):
    text = ' '.join(str(value or '').split())
    return text[:120]


def load_settings(path=None):
    path = path or settings_path()
    settings = DEFAULTS.copy()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            for key in settings:
                if key in BOOL_KEYS:
                    if isinstance(data.get(key), bool):
                        settings[key] = data[key]
                elif isinstance(data.get(key), str) and len(data[key]) <= 2048:
                    settings[key] = data[key]
    except (OSError, UnicodeError, ValueError):
        pass
    if settings['language'] not in ('ru', 'en'):
        settings['language'] = 'ru'
    try:
        settings['connect_timeout'] = str(parse_timeout(settings['connect_timeout']))
    except ValueError:
        settings['connect_timeout'] = DEFAULTS['connect_timeout']
    return settings


def save_settings(values, path=None):
    path = path or settings_path()
    data = {key: str(values.get(key, default)) for key, default in DEFAULTS.items()}
    data['port'] = str(parse_port(data['port']))
    data['connect_timeout'] = str(parse_timeout(data['connect_timeout']))
    for key in BOOL_KEYS:
        data[key] = bool(values.get(key, DEFAULTS[key]))
    data['whitelist_hosts'] = _clean_list(data['whitelist_hosts'])
    data['blocked_hosts'] = _clean_list(data['blocked_hosts'])
    data['server'] = _clean_label(data['server'])
    data['chain'] = _clean_list(data['chain'])
    data['catalog_url'] = str(data['catalog_url']).strip()[:300]
    if data['language'] not in ('ru', 'en'):
        raise ValueError('Unknown interface language')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
