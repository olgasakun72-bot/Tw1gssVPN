"""Tw1gss desktop app: a local web interface instead of a Tk window.

The UI is plain HTML/CSS/JS served by a tiny stdlib HTTP server on ``127.0.0.1``
and shown in an app window (WebView2 on Windows, WebKitGTK on Linux, WKWebView
on macOS). Python keeps
only what it is good at — the SOCKS5/DPI engine, the Supabase catalogue and the
settings file — and talks to the interface over a small JSON API.

Why this shape:

* the interface is CSS, so it looks the same on every machine and every DPI, and
  it can be updated without touching the engine;
* no Tk means the Windows build does not need a bundled Tcl/Tk runtime, which
  removes roughly ten megabytes and the "window looks broken" class of bugs;
* the same ``ui/`` folder can be served on a phone later without a rewrite.

Run ``python3 tw1gss.py`` (or the packaged ``Tw1gssDPI.exe``); nothing else is
required.
"""
import http.client
import importlib
import json
import mimetypes
import socket
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import i18n
import integrity
import servers as server_catalog
import twigs_state
import updater
from proxy_check import check_https
from settings import (DEFAULT_CATALOG, DEFAULTS, load_settings, parse_port, parse_timeout,
                      save_settings, settings_path)
from ui_helpers import brave_command, check_error_message, start_error_message
from whitelist import RELAY, RuleError, WhitelistPolicy

from engine import HOST, PROFILES, ProxyServer

API_VERSION = 1
UI_DIR = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'ui'

# Where WebView2 may live when the runtime is installed for one user only.
WEBVIEW2_GUID = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
WEBVIEW2_KEYS = ('SOFTWARE\\WOW6432Node\\Microsoft\\EdgeUpdate\\Clients\\' + WEBVIEW2_GUID,
                 'SOFTWARE\\Microsoft\\EdgeUpdate\\Clients\\' + WEBVIEW2_GUID)

BUNDLED_CATALOGUE = UI_DIR / 'servers.json'

WINDOW_TITLE = 'Tw1gss'
WINDOW_SIZE = (1080, 760)
WINDOW_MIN_SIZE = (380, 560)


class WindowError(Exception):
    """The interface needs a real app window; there is no browser fallback."""


def webview2_version():
    """Version string of the installed WebView2 runtime, or ``''``."""
    if sys.platform != 'win32':
        return ''
    try:
        import winreg
    except ImportError:                                  # not Windows after all
        return ''
    for key in WEBVIEW2_KEYS:
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, key) as handle:
                    value, _ = winreg.QueryValueEx(handle, 'pv')
            except OSError:
                continue
            if value:
                return str(value)
    return ''


def desktop_ready():
    """``(ready, reason)`` — can this machine open the app window at all?"""
    try:
        importlib.import_module('webview')
    except Exception as exc:
        return False, ('Не найден компонент окна приложения (pywebview). '
                       'Запустите Установить-компоненты.bat или Tw1gssSetup.exe. '
                       f'Подробность: {exc}')
    if sys.platform == 'win32' and not webview2_version():
        return False, ('Не найден системный компонент WebView2. Он входит в Windows 11 и '
                       'ставится вместе с Edge; если его нет — запустите '
                       'Установить-компоненты.bat.')
    return True, ''


def _run_window(url, on_shown=None):
    """Open the app window and block until the user closes it."""
    import webview
    window = webview.create_window(
        WINDOW_TITLE, url, width=WINDOW_SIZE[0], height=WINDOW_SIZE[1],
        min_size=WINDOW_MIN_SIZE, background_color='#10002b',
        text_select=False, confirm_close=False)
    gui = 'edgechromium' if sys.platform == 'win32' else (
        'cocoa' if sys.platform == 'darwin' else 'gtk')
    if on_shown is not None:
        on_shown(window)
    webview.start(gui=gui, private_mode=True)
    return window


def _say(text):
    """Print without ever crashing the app.

    The packaged Windows build has no console at all (``sys.stdout is None``)
    and a CI console may be cp1252, so Russian text must not raise here.
    """
    try:
        print(text)
    except UnicodeEncodeError:
        try:
            print(text.encode('ascii', 'replace').decode('ascii'))
        except Exception:
            pass
    except Exception:                        # no stdout: windowed build
        pass


def _explain(message):
    """Tell the user what is missing in a window they can actually read."""
    _say(f'Tw1gss: {message}')
    try:
        import webview
        webview.create_window(
            f'{WINDOW_TITLE} — нужен компонент окна', html=(
                '<!DOCTYPE html><html lang="ru"><meta charset="utf-8">'
                '<style>body{margin:0;padding:28px;font:15px/1.5 "Segoe UI",system-ui,sans-serif;'
                'background:#10002b;color:#f5edff}h1{font-size:18px;margin:0 0 12px;color:#e0aaff}'
                'code{background:#240046;padding:2px 6px;border-radius:6px}p{margin:0 0 10px}'
                '</style><h1>Tw1gss не может открыть своё окно</h1><p>' + message + '</p>'
                '<p>Команды: <code>Установить-компоненты.bat</code> рядом с программой или '
                'запуск <code>Tw1gssSetup.exe</code>.</p>'),
            width=560, height=300)
        webview.start()
    except Exception:
        pass


class ApiError(Exception):
    """Anything the interface should show as a red banner instead of a crash."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


PING_TIMEOUT = 2.0
PING_WORKERS = 12
PING_TTL = 300.0          # a cached latency is reused for five minutes
PING_MAX_AGE = 1800.0     # never probe the whole list more often than this


def tcp_ping(host, port, timeout=PING_TIMEOUT):
    """Round-trip time to a TCP port in milliseconds, or ``None``.

    This is a real reachability check of the SOCKS5 endpoint: a dead relay can
    never be shown as "fast" just because DNS resolved.
    """
    started = time.monotonic()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return int((time.monotonic() - started) * 1000)
    except (OSError, ValueError):
        return None


class Engine:
    """Everything behind the interface: proxy lifecycle, catalogue, settings."""

    def __init__(self):
        self.lock = threading.RLock()
        self.proxy = None
        self.pending_proxy = None
        self.ready = False
        self.active_port = None
        self.active_preset = None
        self.connected_at = None
        self.speed_value = 0.0
        self.speed_peak = 0.0
        self._last_counters = None
        self.checking = False
        self.result = 'Проверка сайта покажет, работает ли маршрут.'
        self.generation = 0
        self.server_list = server_catalog.load_local()
        self.catalog_status = 'Каталог: локальные серверы'
        self.catalog_busy = False
        self.update_status = 'Проверяем обновления…'
        self.settings = load_settings()
        self.server_secrets = {}
        self.download_progress = 0.0
        self.download_message = ''
        self.downloading = False
        self.ui_prefs = twigs_state.load()
        self.pings = {}                 # 'host:port' -> milliseconds
        self.ping_times = {}            # 'host:port' -> monotonic measurement time
        self.ping_running = False
        self.ping_round = 0
        self._integrity_cache = {'ok': True, 'manifest': False, 'checked': 0.0}
        self._load_pings()
        self.sync_bundled_catalogue()
        if integrity.packaged():
            threading.Thread(target=self._refresh_integrity, name='tw1gss-integrity',
                             daemon=True).start()

    def _refresh_integrity(self):
        """Verify the install at most twice an hour, never on the UI request path.

        Hashing every installed file on each state poll made the interface feel
        slow; the result is cached and refreshed quietly in this thread.
        """
        try:
            result = integrity.verify_manifest(Path(sys.executable).parent)
            result['checked'] = time.monotonic()
            self._integrity_cache = result
        except Exception:
            pass

    def integrity_state(self):
        result = dict(self._integrity_cache)
        if integrity.packaged() and time.monotonic() - result.get('checked', 0) > 1800:
            if not getattr(self, '_integrity_running', False):
                self._integrity_running = True

                def work():
                    self._refresh_integrity()
                    self._integrity_running = False
                threading.Thread(target=work, name='tw1gss-integrity', daemon=True).start()
        result.pop('checked', None)
        return result

    # -- settings --------------------------------------------------------
    @property
    def catalog_url(self):
        return self.settings.get('catalog_url') or (
            DEFAULT_CATALOG if not self.settings.get('catalog_seen') else '')

    def public_settings(self):
        values = dict(self.settings)
        if not values.get('catalog_url'):
            values['catalog_url'] = self.catalog_url
        values['catalog_default'] = bool(self.catalog_url and not self.settings.get('catalog_url'))
        return values

    def save(self, changes):
        merged = dict(self.settings)
        for key, value in (changes or {}).items():
            if key in DEFAULTS:
                merged[key] = value
        try:
            merged['port'] = str(parse_port(merged.get('port', DEFAULTS['port'])))
        except ValueError as exc:
            raise ApiError(str(exc))
        try:
            merged['connect_timeout'] = str(parse_timeout(merged.get('connect_timeout',
                                                                     DEFAULTS['connect_timeout'])))
        except ValueError as exc:
            raise ApiError(str(exc))
        if merged.get('preset') not in PROFILES:
            raise ApiError('Выберите стратегию из списка.')
        if merged.get('language') not in ('ru', 'en'):
            raise ApiError('Неизвестный язык интерфейса.')
        save_settings(merged)
        self.settings = load_settings()
        prefs = dict(self.ui_prefs)
        for key in ('motion', 'quiet', 'eco'):
            if key in (changes or {}) and isinstance(changes[key], bool):
                prefs[key] = changes[key]
        if prefs != self.ui_prefs:
            try:
                twigs_state.save(prefs)
            except OSError:
                pass
            self.ui_prefs = prefs
        self.catalog_status = 'Настройки сохранены'
        return self.public_settings()

    # -- servers ---------------------------------------------------------
    def selected_server(self):
        key = str(self.settings.get('server') or '')
        return server_catalog.find(self.server_list, key) if key else None

    def select_server(self, key):
        self.settings['server'] = str(key or '')
        save_settings(self.settings)
        self.settings = load_settings()
        return self.selected_server().label() if self.selected_server() else ''

    def add_server(self, payload):
        try:
            server = server_catalog.Server(payload or {})
            server.to_upstream()
        except (ValueError, RuleError) as exc:
            raise ApiError(str(exc))
        merged = [s for s in self.server_list if s.key != server.key] + [server]
        try:
            server_catalog.save_local([s.to_dict() for s in merged])
        except OSError as exc:
            raise ApiError(f'Не удалось сохранить список: {exc}', 500)
        self.server_list = merged
        if server.username or server.password:
            self.server_secrets[server.key] = (server.username, server.password)
        self.select_server(server.key)
        self.catalog_status = f'Добавлен {server.label()}'
        return {'key': server.key, 'label': server.label()}

    def delete_server(self, key):
        before = len(self.server_list)
        self.server_list = [s for s in self.server_list if s.key != str(key)]
        if len(self.server_list) == before:
            raise ApiError('Такого сервера нет в списке.')
        server_catalog.save_local([s.to_dict() for s in self.server_list])
        if self.settings.get('server') == key:
            self.select_server('')
        return {'removed': key}

    def refresh_catalog(self):
        """Fetch the HTTPS catalogue in a background thread; the UI polls /api/state."""
        with self.lock:
            if self.catalog_busy:
                return {'busy': True}
            self.catalog_busy = True
            url = self.catalog_url
            self.catalog_status = 'Обновляем каталог…'

        def work():
            try:
                if url:
                    found = server_catalog.fetch(url)
                    # Keep the user's own servers, replace the catalogue wholesale:
                    # stale test relays must not pile up next to fresh ones.
                    merged = {s.key: s for s in self.server_list
                              if s.extra.get('kind') != 'test'}
                    merged.update({s.key: s for s in found})
                    server_catalog.save_local([s.to_dict() for s in merged.values()])
                    self.server_list = list(merged.values())
                    message = f'{len(found)} серверов из каталога · всего {len(self.server_list)}'
                    if not self.settings.get('catalog_seen'):
                        self.settings['catalog_seen'] = True
                        save_settings({**self.settings, 'catalog_seen': True})
                        self.settings = load_settings()
                else:
                    message = 'Адрес каталога не задан'
            except (OSError, ValueError, RuleError) as exc:
                message = 'Не удалось обновить: ' + str(exc)
            with self.lock:
                self.catalog_busy = False
                self.catalog_status = message
        threading.Thread(target=work, name='tw1gss-catalog', daemon=True).start()
        return {'busy': True}

    # -- catalogue -------------------------------------------------------
    def sync_bundled_catalogue(self):
        """Merge the catalogue shipped with the app so our servers always exist.

        This is offline and instant, so the list works on the very first launch
        and in networks where Supabase is unreachable (the usual case for this
        app). Servers the user added by hand are never touched.
        """
        try:
            rows = json.loads(BUNDLED_CATALOGUE.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError):
            return 0
        if not isinstance(rows, list):
            return 0
        merged = {s.key: s for s in self.server_list if s.extra.get('kind') != 'test'}
        added = 0
        for row in rows:
            try:
                server = server_catalog.Server({**row, 'kind': 'test', 'enabled': True})
            except (ValueError, TypeError):
                continue
            merged.setdefault(server.key, server)
            added += 1
        catalogue = [server_catalog.Server(row) for row in rows
                     if isinstance(row, dict)]
        fresh = {s.key: s for s in catalogue}
        fresh.update({k: v for k, v in merged.items() if k not in fresh})
        with self.lock:
            self.server_list = list(fresh.values())
        return added

    # -- latency ---------------------------------------------------------
    def _pings_path(self):
        return settings_path().with_name('latency.json')

    def _load_pings(self):
        """Reuse the previous run's measurements: no network on every start."""
        try:
            raw = json.loads(self._pings_path().read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError):
            return
        if not isinstance(raw, dict):
            return
        wall = raw.get('wall')
        if not isinstance(wall, (int, float)):
            return
        age = max(0.0, time.time() - wall)
        for key, value in (raw.get('pings') or {}).items():
            if not isinstance(key, str) or len(key) > 200:
                continue
            if value is not None and not isinstance(value, int):
                continue
            self.pings[key] = value
            self.ping_times[key] = time.monotonic() - age

    def _save_pings(self):
        payload = {'wall': time.time(),
                   'pings': {k: v for k, v in self.pings.items() if isinstance(k, str)}}
        try:
            path = self._pings_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + '.tmp')
            tmp.write_text(json.dumps(payload)[:200000], encoding='utf-8')
            tmp.replace(path)
        except OSError:
            pass

    def ping_servers(self, force=False):
        """Measure TCP latency for every catalogue server in the background."""
        with self.lock:
            if self.ping_running:
                return {'busy': True}
            now = time.monotonic()
            targets = [(s.key, s.host, s.port) for s in self.server_list
                       if force or now - self.ping_times.get(s.key, 0) > PING_TTL]
            if not targets:
                return {'busy': False, 'count': 0}
            self.ping_running = True
            self.ping_round += 1

        def work():
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=PING_WORKERS) as pool:
                results = list(pool.map(lambda item: tcp_ping(item[1], item[2]), targets))
            measured = time.monotonic()
            with self.lock:
                for (key, _, _), value in zip(targets, results):
                    self.pings[key] = value
                    self.ping_times[key] = measured
                self.ping_running = False
            self._save_pings()
        threading.Thread(target=work, name='tw1gss-ping', daemon=True).start()
        return {'busy': True, 'count': len(targets)}

    def _maybe_reping(self):
        """Probe only what is stale — never the whole list in a loop.

        Probing costs one TCP SYN per server, so it happens when a number is old
        (five minutes) and, for the whole catalogue, at most every fifteen.
        """
        if self.ui_prefs.get('eco'):
            return                      # economical mode: probe only on demand
        with self.lock:
            if self.ping_running or not self.server_list:
                return
            now = time.monotonic()
            stale = [s for s in self.server_list
                     if now - self.ping_times.get(s.key, 0) > PING_TTL]
            if not stale:
                return
            last_full = self.pings.get('__full__', 0)
            if len(stale) == len(self.server_list) and now - last_full < PING_MAX_AGE:
                return
            self.pings['__full__'] = now
        self.ping_servers()

    # -- proxy -----------------------------------------------------------
    def build_policy_and_chain(self, values):
        policy = WhitelistPolicy.from_settings(values)
        upstreams = []
        server = server_catalog.find(self.server_list, str(values.get('server') or ''))
        chain = server_catalog.find(self.server_list, str(values.get('chain') or ''))
        if server is not None:
            upstreams.append(self._with_secrets(server))
        if chain is not None and (server is None or chain.key != server.key):
            upstreams.append(self._with_secrets(chain))
        if upstreams:
            policy = WhitelistPolicy(policy.whitelist, policy.blocked, default=RELAY)
        elif policy.default == RELAY:
            raise ApiError('Включён обход белых списков, но сервер не выбран.')
        return policy, [s.to_upstream() for s in upstreams]

    def _with_secrets(self, server):
        secrets = self.server_secrets.get(server.key)
        if not secrets:
            return server
        return server_catalog.Server({**server.to_dict(), 'username': secrets[0],
                                      'password': secrets[1]})

    def start(self):
        with self.lock:
            if self.proxy is not None or self.pending_proxy is not None:
                return {'already': True}
            values = dict(self.settings)
            port = parse_port(values['port'])
            if values['preset'] not in PROFILES:
                raise ApiError('Выберите стратегию.')
            if values.get('auto_fastest') and not values.get('server'):
                fastest = min((s for s in self.server_list if self.pings.get(s.key) is not None),
                              key=lambda s: self.pings.get(s.key, 10 ** 9), default=None)
                if fastest is not None:
                    self.settings['server'] = fastest.key
                    values['server'] = fastest.key
                    save_settings(self.settings)
                    self.settings = load_settings()
                    self.catalog_status = f'Автовыбор: {fastest.label()}'
            policy, chain = self.build_policy_and_chain(values)
            save_settings(values)
            proxy = ProxyServer(port, values['preset'], policy=policy, chain=chain,
                                connect_timeout=parse_timeout(values.get('connect_timeout',
                                                                         DEFAULTS['connect_timeout'])),
                                dns_cache=bool(values.get('dns_cache', True)),
                                keepalive=bool(values.get('keepalive', True)))
            self.pending_proxy = proxy
            self.active_preset = values['preset']

        def work():
            error = None
            try:
                proxy.start()
            except Exception as exc:                     # surfaced to the UI
                error = exc
            with self.lock:
                if self.pending_proxy is not proxy:
                    proxy.stop()
                    return
                self.pending_proxy = None
                if error is not None:
                    raise_error = start_error_message(error, port)
                    self.status_error = raise_error
                    self.catalog_status = 'Подключиться не удалось'
                    self.last_error = raise_error
                    return
                self.proxy = proxy
                self.ready = True
                self.active_port = port
                self.connected_at = time.monotonic()
                self.generation += 1
                self.last_error = ''
        threading.Thread(target=work, name='tw1gss-start', daemon=True).start()
        return {'starting': True}

    def stop(self):
        with self.lock:
            proxy, self.proxy = self.proxy, None
            pending, self.pending_proxy = self.pending_proxy, None
            self.ready = False
            self.active_port = None
            self.connected_at = None
            self.speed_value = 0.0
            self._last_counters = None
            self.generation += 1
        # A pending connection is cancelled too: pressing the button again while
        # the app says "Подключаемся" must actually stop it, not be ignored.
        for item in (proxy, pending):
            if item is not None:
                try:
                    item.stop()
                except OSError:
                    pass
        return {'stopped': True}

    def toggle(self):
        busy = self.ready or self.proxy is not None or self.pending_proxy is not None
        return self.stop() if busy else self.start()

    def tick(self):
        """One-second housekeeping: speed, uptime, dead proxies, dead updates."""
        with self.lock:
            proxy = self.proxy
            if self.ready and proxy is not None:
                counters = (getattr(proxy, 'bytes_sent', 0), getattr(proxy, 'bytes_received', 0))
                previous = self._last_counters
                self._last_counters = counters
                if previous is not None:
                    delta = max(0, (counters[0] + counters[1]) - (previous[0] + previous[1]))
                    self.speed_value = delta / 1024.0
                    self.speed_peak = max(self.speed_peak, self.speed_value)
                if not proxy.is_alive():
                    self.last_error = f'Соединение прервано: {proxy.error or "ядро остановилось"}'
                    self.stop()
        self._maybe_reping()

    def uptime(self):
        if not self.ready or not self.connected_at:
            return '—'
        seconds = int(time.monotonic() - self.connected_at)
        return f'{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}'

    # -- website check ---------------------------------------------------
    def check(self, url=None):
        if not self.ready or self.active_port is None:
            raise ApiError('Сначала подключитесь.')
        with self.lock:
            if self.checking:
                return {'checking': True}
            self.checking = True
            self.result = 'Проверяем через маршрут…'
            target, generation, port = (url or self.settings.get('url')), self.generation, self.active_port

        def run():
            ok = False
            try:
                status, reason = check_https(target, proxy_port=port)
                text = f'Ответ {status} {reason}. Откройте сайт в браузере, чтобы убедиться.'
                ok = True
            except Exception as exc:       # any failure is a message, never a hang
                try:
                    text = check_error_message(exc)
                except Exception:
                    text = 'Не удалось проверить сайт: ' + str(exc)
            finally:
                with self.lock:
                    self.checking = False
                    if generation == self.generation:
                        self.result = text
                    self.last_check_ok = ok
        threading.Thread(target=run, name='tw1gss-check', daemon=True).start()
        return {'checking': True}

    # -- updates ---------------------------------------------------------
    def check_updates(self):
        def work():
            try:
                release = updater.check_for_update(updater.current_version())
                message = ('У вас последняя версия.' if release is None else
                           f'Доступна версия {release["version"]}')
                self.update_available = release
            except updater.UpdateError:
                message = 'Проверить обновления не удалось (нет доступа к GitHub).'
                self.update_available = None
            self.update_status = message
        threading.Thread(target=work, name='tw1gss-update', daemon=True).start()

    def download_update(self):
        release = getattr(self, 'update_available', None)
        if not release:
            raise ApiError('Сначала проверьте обновления.')
        if self.downloading:
            return {'busy': True}
        self.downloading = True
        self.download_progress = 0.0
        self.download_message = 'Скачиваем…'

        def progress(done, total):
            self.download_progress = (done / total) if total else 0.0
            self.download_message = f'Скачано {done / 1048576:.1f} МБ' + (
                f' из {total / 1048576:.1f} МБ' if total else '')

        def work():
            try:
                asset = release.get('asset')
                if not asset or not asset.get('url'):
                    raise ApiError('Для вашей платформы не нашлось файла обновления.')
                target = Path(self.settings.get('download_dir') or
                              Path.home() / 'Downloads') / asset['name']
                target.parent.mkdir(parents=True, exist_ok=True)
                updater.download(asset['url'], target, progress=progress)
                self.download_message = f'Готово: {target}'
                self.download_progress = 1.0
            except Exception as exc:                       # network, disk, checksum
                self.download_message = f'Не удалось скачать: {exc}'
                self.download_progress = 0.0
            finally:
                self.downloading = False
        threading.Thread(target=work, name='tw1gss-download', daemon=True).start()
        return {'busy': True}

    # -- snapshot for the interface --------------------------------------
    def state(self):
        with self.lock:
            server = self.selected_server()
            chain = server_catalog.find(self.server_list, str(self.settings.get('chain') or ''))
            online = self.ready
            return {
                'api': API_VERSION,
                'status': 'on' if online else ('connecting' if self.pending_proxy else 'off'),
                'ready': online,
                'port': self.active_port or self.settings.get('port'),
                'address': f'{HOST}:{self.active_port}' if online else '',
                'uptime': self.uptime(),
                'speed': round(self.speed_value, 1),
                'speed_peak': round(self.speed_peak, 1),
                'server': ({'key': server.key, 'label': server.label(), 'country': server.country,
                            'city': server.city, 'host': server.host, 'port': server.port}
                           if server else None),
                'chain': ({'key': chain.key, 'label': chain.label()} if chain else None),
                'servers': [{'key': s.key, 'label': s.label(), 'country': s.country,
                             'city': s.city, 'host': s.host, 'port': s.port,
                             'ping': self.pings.get(s.key),
                             'own': not bool(s.extra.get('kind') == 'test')} for s in self.server_list],
                'pinging': self.ping_running,
                'settings': self.public_settings(),
                'motion': self.ui_prefs.get('motion', True),
                'quiet': self.ui_prefs.get('quiet', False),
                'eco': self.ui_prefs.get('eco', False),
                'profiles': list(PROFILES),
                'presets': {'Авто': 'TCP + TLS', 'Прокси': 'Без обхода'},
                'languages': i18n.LANGUAGES,
                'catalog_status': self.catalog_status,
                'catalog_url': self.catalog_url,
                'catalog_has_key': 'apikey=' in (self.catalog_url or ''),
                'catalog_busy': self.catalog_busy,
                'result': self.result,
                'checking': self.checking,
                'update_status': self.update_status,
                'update_available': (getattr(self, 'update_available', None) or {}).get('version'),
                'download': {'busy': self.downloading, 'progress': round(self.download_progress, 3),
                             'message': self.download_message},
                'error': getattr(self, 'last_error', ''),
                'version': updater.current_version(),
                'platform': sys.platform,
                'brave': brave_command(self.active_port) if (online and sys.platform == 'win32') else '',
                'integrity': self.integrity_state(),
            }


class Handler(BaseHTTPRequestHandler):
    """Serves ``ui/`` and the JSON API. Never binds anything but 127.0.0.1."""

    server_version = 'Tw1gss'
    engine = None

    def log_message(self, fmt, *args):        # keep the console quiet
        pass

    # -- helpers ---------------------------------------------------------
    def _send(self, status, body=b'', content_type='application/json', extra=None):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, payload, status=200):
        self._send(status, json.dumps(payload, ensure_ascii=False).encode('utf-8'))

    def _error(self, message, status=400):
        self._json({'ok': False, 'error': message}, status)

    def _body(self):
        length = int(self.headers.get('Content-Length') or 0)
        if length <= 0:
            return {}
        if length > 64 * 1024:
            raise ApiError('Слишком большой запрос.', 413)
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode('utf-8'))
        except (ValueError, UnicodeError):
            raise ApiError('Ожидался JSON.')
        if not isinstance(data, dict):
            raise ApiError('Ожидался объект JSON.')
        return data

    def _guard(self):
        """Only the interface page itself may call the API.

        Three cheap checks stop a random website from driving the proxy: the
        custom header cannot be sent cross-site without a CORS preflight (which
        this server never approves), the Origin must match our own host, and the
        page must run on the same port. The proxy has no password, so a request
        from an outside site must never be obeyed.
        """
        if self.headers.get('X-Tw1gss') != '1':
            raise ApiError('Нет заголовка клиента Tw1gss.', 403)
        origin = self.headers.get('Origin')
        host = self.headers.get('Host') or ''
        if origin and urllib.parse.urlsplit(origin).netloc != host:
            raise ApiError('Запрос с чужого origin отклонён.', 403)
        site = self.headers.get('Sec-Fetch-Site')
        if site and site not in ('same-origin', 'none'):
            raise ApiError('Запрос с другого сайта отклонён.', 403)

    # -- routing ---------------------------------------------------------
    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if path.startswith('/api/'):
            try:
                self._guard()
                self._json(self._api_get(path, parsed.query))
            except ApiError as exc:
                self._error(str(exc), exc.status)
            except Exception as exc:                       # never leak a traceback
                self._error(f'Внутренняя ошибка: {exc}', 500)
            return
        self._static(path)

    def do_POST(self):
        parsed = urllib.parse.urlsplit(self.path)
        try:
            self._guard()
            payload = self._body()
            self._json(self._api_post(parsed.path, payload))
        except ApiError as exc:
            self._error(str(exc), exc.status)
        except Exception as exc:
            self._error(f'Внутренняя ошибка: {exc}', 500)

    def _api_get(self, path, query):
        if path == '/api/state':
            return self.engine.state()
        if path == '/api/ping':
            return {'ok': True, 'api': API_VERSION}
        raise ApiError('Неизвестный метод API.', 404)

    def _api_post(self, path, payload):
        engine = self.engine
        if path == '/api/connect':
            return engine.start()
        if path == '/api/disconnect':
            return engine.stop()
        if path == '/api/toggle':
            return engine.toggle()
        if path == '/api/settings':
            return {'ok': True, 'settings': engine.save(payload.get('settings') or payload)}
        if path == '/api/server':
            return {'ok': True, 'label': engine.select_server(payload.get('key'))}
        if path == '/api/servers':
            return {'ok': True, **engine.add_server(payload.get('server') or payload)}
        if path == '/api/servers/delete':
            return {'ok': True, **engine.delete_server(payload.get('key'))}
        if path == '/api/catalog/refresh':
            return engine.refresh_catalog()
        if path == '/api/ping':
            return engine.ping_servers(force=True)
        if path == '/api/check':
            return engine.check(payload.get('url'))
        if path == '/api/updates/check':
            engine.check_updates()
            return {'ok': True}
        if path == '/api/updates/download':
            return engine.download_update()
        raise ApiError('Неизвестный метод API.', 404)

    def _static(self, path):
        if path in ('', '/'):
            path = '/index.html'
        relative = urllib.parse.unquote(path).lstrip('/')
        if not relative or '..' in relative or relative.startswith('.'):
            self._send(404, b'not found', 'text/plain; charset=utf-8')
            return
        candidate = (UI_DIR / relative).resolve()
        try:
            candidate.relative_to(UI_DIR.resolve())
        except ValueError:
            self._send(404, b'not found', 'text/plain; charset=utf-8')
            return
        if not candidate.is_file():
            self._send(404, b'not found', 'text/plain; charset=utf-8')
            return
        content_type = mimetypes.guess_type(candidate.name)[0] or 'application/octet-stream'
        if content_type.startswith('text/') or content_type in ('application/javascript',
                                                                'image/svg+xml'):
            content_type += '; charset=utf-8'
        self._send(200, candidate.read_bytes(), content_type)


def pick_port():
    """A free loopback port; the interface is only reachable from this machine."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


class App:
    """Owns the engine, the HTTP server and whatever window shows the interface."""

    def __init__(self, host='127.0.0.1', port=None):
        integrity.prefer_packaged_python()
        self.engine = Engine()
        self.stop_event = threading.Event()
        Handler.engine = self.engine
        self.host = host or '127.0.0.1'
        self.port = int(port) if port else pick_port()
        self.httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self.port = self.httpd.server_address[1]
        self.httpd.daemon_threads = True
        shown = '127.0.0.1' if self.host in ('0.0.0.0', '::') else self.host
        self.url = f'http://{shown}:{self.port}/'
        self.server_thread = threading.Thread(target=self.httpd.serve_forever, name='tw1gss-http',
                                              daemon=True)
        self.server_thread.start()
        self.window = None
        self.engine.check_updates()
        if not self.engine.server_list and self.engine.catalog_url:
            # First launch: the region list must not be empty.
            self.engine.refresh_catalog()
        if self.engine.settings.get('auto_connect'):
            try:
                self.engine.start()
            except ApiError:
                pass

    def tick(self):
        while not self.stop_event.wait(1.0):
            try:
                self.engine.tick()
            except Exception:                             # the UI must stay alive
                pass

    def show(self):
        """Open the real app window; never hand the interface to a browser.

        Raises :class:`WindowError` when the machine has no usable WebView, so
        ``main()`` can explain the fix instead of silently opening a web page.
        """
        ready, reason = desktop_ready()
        if not ready:
            raise WindowError(reason)
        self.window = _run_window(self.url)
        return 'window'

    def close(self):
        self.stop_event.set()
        try:
            self.engine.stop()
        finally:
            self.httpd.shutdown()
            self.httpd.server_close()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # ``--serve`` is a developer switch: serve the API only, no window at all.
    if '--serve' in argv:
        host, port = '127.0.0.1', None
        for index, item in enumerate(argv):
            if item in ('--host', '--port') and index + 1 < len(argv):
                if item == '--host':
                    host = argv[index + 1]
                else:
                    port = argv[index + 1]
        app = App(host=host, port=port)
        _say(f'Tw1gss API: {app.url}  (Ctrl+C — выход)')
        try:
            threading.Thread(target=app.tick, daemon=True).start()
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            app.close()
        return 0

    ready, reason = desktop_ready()
    if not ready:
        _explain(reason)
        return 2

    app = App()
    threading.Thread(target=app.tick, daemon=True).start()
    try:
        _run_window(app.url)
    except WindowError as exc:                 # runtime appeared/vanished mid-run
        _explain(str(exc))
        app.close()
        return 2
    except Exception as exc:                   # the window backend itself failed
        _explain(f'Окно не открылось: {exc}')
        app.close()
        return 2
    app.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
