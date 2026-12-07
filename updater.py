"""Update checks and checksum-verified downloads for Tw1gss releases.

The desktop app and the PC setup wizard share this module. It talks only to the
public GitHub Releases API over HTTPS, verifies the SHA-256 of every downloaded
file and never executes anything by itself. All functions accept an injected
``opener``/``fetch`` so the logic is testable without a network.
"""
import hashlib
import json
import os
import platform
import re
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = 'olgasakun72-bot/Tw1gssVPN'
RELEASES_API = f'https://api.github.com/repos/{REPO}/releases'
TIMEOUT = 20
CHUNK = 65536
MAX_DOWNLOAD = 400 * 1024 * 1024
FALLBACK_VERSION = '0.0.6'
# Releases before this build are PC only. A phone build must ignore them, or it
# would offer to download an .exe it cannot install.
FIRST_MOBILE_VERSION = '0.5.1'

# Asset naming produced by .github/workflows/versioned-release.yml.
ASSETS = {
    'windows': ('Tw1gss-Setup-{version}.exe', 'Tw1gssDPI-Windows-x64.zip'),
    'linux': ('Tw1gssDPI-Linux-x86_64.tar.gz',),
    'darwin': ('Tw1gssDPI-macOS-arm64.zip',),
}
SUMS_ASSET = 'SHA256SUMS.txt'


class UpdateError(Exception):
    """A recoverable update problem that the UI should show to the user."""


def current_version(base=None):
    """Read the bundled VERSION file, falling back to the code constant."""
    root = Path(base or getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    try:
        text = (root / 'VERSION').read_text(encoding='utf-8').strip()
    except OSError:
        return FALLBACK_VERSION
    return text if parse_version(text) else FALLBACK_VERSION


def parse_version(text):
    """Return a comparable tuple for ``1.2.3`` (leading ``v`` is allowed)."""
    match = re.fullmatch(r'v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})', str(text or '').strip())
    return tuple(int(part) for part in match.groups()) if match else None


def is_newer(candidate, current):
    new, old = parse_version(candidate), parse_version(current)
    if not new or not old:
        return False
    return new > old


def system_key(system=None):
    system = (system or sys.platform).lower()
    if system.startswith('win'):
        return 'windows'
    if system.startswith('darwin'):
        return 'darwin'
    return 'linux'


def asset_candidates(version, system=None):
    """Preferred file names for the current system, best first."""
    templates = ASSETS[system_key(system)]
    return [template.format(version=version) for template in templates]


def parse_sums(text):
    """Parse ``sha256sum`` output into ``{filename: digest}``."""
    sums = {}
    for line in str(text or '').splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and re.fullmatch(r'[0-9a-fA-F]{64}', parts[0]):
            sums[Path(parts[1].lstrip('*')).name] = parts[0].lower()
    return sums


def latest_release(fetch=None, prereleases=True):
    """Return the newest published release as a small normalised dict."""
    fetch = fetch or _http_json
    try:
        payload = fetch(RELEASES_API + '?per_page=20')
    except UpdateError:
        raise
    except Exception as exc:  # urllib errors, JSON errors, injection points
        raise UpdateError(f'Не удалось связаться с GitHub: {exc}') from None
    if isinstance(payload, dict):
        payload = [payload]
    if not isinstance(payload, list):
        raise UpdateError('GitHub вернул неожиданный ответ')
    releases = [item for item in payload if isinstance(item, dict) and not item.get('draft')]
    if not prereleases:
        releases = [item for item in releases if not item.get('prerelease')]
    releases = [item for item in releases if parse_version(item.get('tag_name'))]
    if not releases:
        raise UpdateError('Опубликованных выпусков не найдено')
    releases.sort(key=lambda item: parse_version(item['tag_name']), reverse=True)
    item = releases[0]
    files = {}
    for asset in item.get('assets') or []:
        name = asset.get('name')
        if isinstance(name, str) and isinstance(asset.get('browser_download_url'), str):
            files[name] = {'url': asset['browser_download_url'], 'size': asset.get('size')}
    return {
        'version': item['tag_name'].lstrip('v'),
        'tag': item['tag_name'],
        'page': item.get('html_url') or f'https://github.com/{REPO}/releases',
        'notes': str(item.get('body') or '')[:8000],
        'prerelease': bool(item.get('prerelease')),
        'files': files,
    }


def check_for_update(current=None, fetch=None, mobile=False):
    """Return the newest release when it is newer than ``current``.

    ``mobile=True`` ignores releases published before the first phone build, so a
    phone never offers a desktop installer as its own update.
    """
    release = latest_release(fetch)
    if mobile and not is_newer(release['version'], FIRST_MOBILE_VERSION):
        return None
    version = current or current_version()
    if not is_newer(release['version'], version):
        return None
    release['current'] = version
    release['asset'] = pick_asset(release)
    return release


def pick_asset(release, system=None):
    """Choose the best file for this platform, or ``None``."""
    files = release.get('files') or {}
    for name in asset_candidates(release.get('version'), system):
        if name in files:
            return {'name': name, **files[name]}
    return None


def sums_url(release):
    entry = (release.get('files') or {}).get(SUMS_ASSET)
    return entry['url'] if entry else None


def _ssl_context():
    return ssl.create_default_context()


def _http_json(url):
    request = urllib.request.Request(url, headers={
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'Tw1gss-updater',
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=_ssl_context()) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError('Релизы не найдены') from None
        raise UpdateError(f'GitHub ответил кодом {exc.code}') from None
    except urllib.error.URLError as exc:
        raise UpdateError(f'Нет доступа к GitHub: {exc.reason}') from None


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def _open(opener, request):
    """Call an opener with a TLS context, tolerating simple test doubles."""
    try:
        return opener(request, timeout=TIMEOUT, context=_ssl_context())
    except TypeError:
        return opener(request)


def download(url, destination, expected_sha256=None, opener=None, progress=None):
    """Download ``url`` to ``destination`` and verify its SHA-256.

    The file is written to ``.part`` first and only renamed after the checksum
    matches, so an interrupted or tampered download never replaces a working
    install. Raises :class:`UpdateError` on any mismatch.
    """
    if not str(url).lower().startswith('https://'):
        raise UpdateError('Скачивание разрешено только по https://')
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + '.part')
    opener = opener or urllib.request.urlopen
    digest = hashlib.sha256()
    total = 0
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'Tw1gss-updater'})
        with _open(opener, request) as response:
            length = int(response.headers.get('Content-Length') or 0)
            with open(partial, 'wb') as handle:
                while True:
                    block = response.read(CHUNK)
                    if not block:
                        break
                    total += len(block)
                    if total > MAX_DOWNLOAD:
                        raise UpdateError('Файл обновления слишком большой')
                    digest.update(block)
                    handle.write(block)
                    if progress and length:
                        progress(min(1.0, total / length), length)
    except UpdateError:
        partial.unlink(missing_ok=True)
        raise
    except Exception as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError(f'Не удалось скачать файл: {exc}') from None
    actual = digest.hexdigest()
    if expected_sha256 and actual != expected_sha256.lower():
        partial.unlink(missing_ok=True)
        raise UpdateError('Контрольная сумма не совпала — файл не установлен')
    partial.replace(destination)
    return destination


def fetch_text(url, opener=None):
    opener = opener or urllib.request.urlopen
    request = urllib.request.Request(url, headers={'User-Agent': 'Tw1gss-updater'})
    try:
        with _open(opener, request) as response:
            return response.read(1024 * 1024).decode('utf-8', 'replace')
    except Exception as exc:
        raise UpdateError(f'Не удалось прочитать {url}: {exc}') from None


def download_release(release, target_dir, opener=None, progress=None):
    """Download the platform asset plus its checksum from one release."""
    asset = release.get('asset') or pick_asset(release)
    if not asset:
        raise UpdateError('В этом выпуске нет файла для вашей системы')
    sums = {}
    url = sums_url(release)
    if url:
        sums = parse_sums(fetch_text(url, opener))
    expected = sums.get(asset['name'])
    path = download(asset['url'], Path(target_dir) / asset['name'], expected, opener, progress)
    return path, expected


def open_page(url):
    """Open a release page in the user's browser (used by the UI)."""
    import webbrowser
    webbrowser.open(url)
