"""Local application settings, with no third-party dependencies."""
import json
import os
from pathlib import Path

DEFAULTS = {
    'port': '1080',
    'preset': 'TCP: разделение',
    'url': 'https://example.com/',
    'language': 'ru',
}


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


def load_settings(path=None):
    path = path or settings_path()
    settings = DEFAULTS.copy()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            for key in settings:
                if isinstance(data.get(key), str) and len(data[key]) <= 2048:
                    settings[key] = data[key]
    except (OSError, UnicodeError, ValueError):
        pass
    if settings['language'] not in ('ru', 'en'):
        settings['language'] = 'ru'
    return settings


def save_settings(values, path=None):
    path = path or settings_path()
    data = {key: str(values.get(key, default)) for key, default in DEFAULTS.items()}
    data['port'] = str(parse_port(data['port']))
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
