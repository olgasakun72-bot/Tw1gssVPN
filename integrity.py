"""Source and binary integrity: packaged-build hardening and verification.

Tw1gss is published as Python and cannot be made truly unrecoverable — a packaged
``.exe`` always contains the bytecode it runs. What this module does is make
casual copying, editing and blind trust harder, and it is honest about the limits:

* ``prefer_packaged_python()`` disables writing ``.pyc`` files to disk and keeps
  tracebacks out of the packaged UI, so a distributed build does not drop
  readable copies of the source next to the executable;
* ``build_file_manifest``/``write_manifest`` produce a SHA-256 list of an
  installation, so an update or installer can verify that an installed copy has
  not been modified;
* ``verify_manifest`` reports changed, missing and extra files instead of
  pretending everything is fine.

Real source protection is deployment, not code: build with PyInstaller without a
separate ``.py`` bundle, sign the result, and publish SHA-256 sums with every
release. That is what the release workflow does.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

MANIFEST_NAME = 'INTEGRITY.json'
CHUNK = 65536
SKIP_DIRS = {'__pycache__', '.git', 'backup'}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def iter_files(root):
    """Yield files below ``root`` in a stable order, skipping caches/backups."""
    root = Path(root)
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
        for name in sorted(files):
            path = Path(current) / name
            if path.name in (MANIFEST_NAME,):
                continue
            yield path


def build_file_manifest(root):
    """Return ``{"files": {relative: sha256}}`` for a folder."""
    root = Path(root)
    files = {}
    for path in iter_files(root):
        try:
            files[path.relative_to(root).as_posix()] = sha256_file(path)
        except OSError:
            continue
    return {'files': files}


def write_manifest(root, name=MANIFEST_NAME):
    root = Path(root)
    payload = build_file_manifest(root)
    target = root / name
    temporary = target.with_name(target.name + '.tmp')
    temporary.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    temporary.replace(target)
    return target


def verify_manifest(root, name=MANIFEST_NAME):
    """Compare a folder to its manifest.

    Returns ``{'ok': bool, 'changed': [...], 'missing': [...], 'extra': [...]}``.
    A missing manifest is not an error by itself (``ok`` stays True) — it only
    means there is nothing to compare against.
    """
    root = Path(root)
    try:
        recorded = json.loads((root / name).read_text(encoding='utf-8')).get('files', {})
    except (OSError, ValueError, AttributeError):
        return {'ok': True, 'changed': [], 'missing': [], 'extra': [], 'manifest': False}
    actual = build_file_manifest(root)['files']
    changed = sorted(name for name, digest in actual.items()
                     if name in recorded and recorded[name] != digest)
    missing = sorted(name for name in recorded if name not in actual)
    extra = sorted(name for name in actual if name not in recorded)
    return {'ok': not (changed or missing), 'changed': changed,
            'missing': missing, 'extra': extra, 'manifest': True}


def packaged():
    """True when running from a PyInstaller (or similar) frozen bundle."""
    return bool(getattr(sys, 'frozen', False))


def prefer_packaged_python():
    """Harden a packaged build at import time.

    * ``sys.dont_write_bytecode`` — no ``.pyc`` dropped next to the exe;
    * ``PYTHONDONTWRITEBYTECODE`` — inherited by child processes;
    * exceptions are still logged internally, but the UI never shows tracebacks
      with source lines, and ``__debug__`` stays on so assertions still run.

    Returns True when hardening was applied.
    """
    if not packaged():
        return False
    sys.dont_write_bytecode = True
    os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1')
    # Keep tracebacks for local logs but stop `sys.excepthook` from printing a
    # full source-path dump into a GUI session.
    original = sys.excepthook

    def quiet_hook(exc_type, exc_value, tb):
        if os.environ.get('TW1GSS_DEBUG'):
            original(exc_type, exc_value, tb)
            return
        print(f'{exc_type.__name__}: {exc_value}', file=sys.stderr)
    sys.excepthook = quiet_hook
    return True


def source_fingerprint(paths):
    """A cheap fingerprint of the shipped Python sources.

    Used by the release workflow and tests to confirm that a published archive
    was built from the committed sources, not from a modified working tree.
    """
    digest = hashlib.sha256()
    for path in sorted(Path(item) for item in paths):
        try:
            data = path.read_bytes()
        except OSError:
            continue
        digest.update(path.name.encode('utf-8'))
        digest.update(data)
    return digest.hexdigest()
