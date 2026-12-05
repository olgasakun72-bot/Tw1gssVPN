"""Tw1gss PC Setup: a small Tk installer and updater for the desktop build.

The wizard installs the portable archive produced by the release workflow into
the user's home directory, creates Start-menu and desktop shortcuts, and can
update that installation later without touching the user's settings, pet data or
server catalog.

Design choices that keep it small and safe:

* pure standard library — no installer runtime, no third-party packages;
* everything the wizard writes stays inside ``~/.tw1gss`` (or the folder you
  pick), so uninstalling is simply deleting that folder;
* every download is verified against the release ``SHA256SUMS.txt``;
* the previous version is moved to ``backup/`` before files are replaced, and a
  failed update restores it.

Usage::

    python tw1gss_setup.py                 # graphical wizard
    python tw1gss_setup.py --silent        # install/update without a UI
    python tw1gss_setup.py --check         # only report a newer version
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import zipfile
from pathlib import Path

import updater

try:  # The wizard needs Tk; silent installs and tests must work without it.
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:  # pragma: no cover - exercised on headless Linux
    tk = ttk = None

APP_NAME = 'Tw1gss'
DATA_DIRNAME = '.tw1gss'
MANIFEST = 'install.json'
# Same violet palette as the app (#10002b … #e0aaff).
BG = '#10002b'
SURFACE = '#240046'
FIELD = '#1b0136'
BORDER = '#3c096c'
TEXT = '#f5edff'
MUTED = '#b9a3d6'
ACCENT = '#c77dff'
DARK = '#170029'
FONT = 'Segoe UI'

EXECUTABLES = {
    'windows': 'Tw1gssDPI.exe',
    'linux': 'Tw1gssDPI/Tw1gssDPI',
    'darwin': 'Tw1gssDPI.app/Contents/MacOS/Tw1gssDPI',
}


# ---------------------------------------------------------------- filesystem

def data_dir():
    override = os.environ.get('TW1GSS_HOME')
    return Path(override) if override else Path.home() / DATA_DIRNAME


def install_dir(target=None):
    return Path(target or data_dir()) / 'current'


def manifest_path(target=None):
    return Path(target or data_dir()) / MANIFEST


def read_manifest(target=None):
    try:
        data = json.loads(manifest_path(target).read_text(encoding='utf-8'))
    except (OSError, ValueError, UnicodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_manifest(values, target=None):
    path = manifest_path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(values, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)
    return path


def installed_version(target=None):
    manifest = read_manifest(target)
    if manifest.get('version'):
        return manifest['version']
    version_file = install_dir(target) / 'VERSION'
    try:
        return version_file.read_text(encoding='utf-8').strip()
    except OSError:
        return None


def executable_path(target=None):
    return install_dir(target) / EXECUTABLES[updater.system_key()]


def extract(archive, destination):
    """Unpack a release archive into ``destination`` with path-traversal guards."""
    archive = Path(archive)
    destination = Path(destination).resolve()
    handlers = {'.zip': zipfile.ZipFile, '.tar.gz': lambda p: tarfile.open(p, 'r:gz')}
    name = archive.name
    opener = handlers.get('.tar.gz') if name.endswith('.tar.gz') else handlers.get('.zip')
    if opener is None:
        raise updater.UpdateError('Неизвестный формат архива: ' + name)
    if name.endswith('.tar.gz'):
        with opener(archive) as bundle:
            for member in bundle.getmembers():
                target = (destination / member.name).resolve()
                if not str(target).startswith(str(destination) + os.sep) and target != destination:
                    raise updater.UpdateError('Архив содержит небезопасный путь')
                if member.issym() or member.islnk():
                    continue
            if hasattr(tarfile, 'data_filter'):
                bundle.extractall(destination, filter='data')
            else:  # Python < 3.11.4 has no extraction filter; members are checked above.
                bundle.extractall(destination)
    else:
        with opener(archive) as bundle:
            for info in bundle.infolist():
                target = (destination / info.filename).resolve()
                if not str(target).startswith(str(destination) + os.sep) and target != destination:
                    raise updater.UpdateError('Архив содержит небезопасный путь')
            bundle.extractall(destination)
    return destination


def _move_into_place(staged, target):
    """Replace ``target`` with ``staged``, keeping a one-version backup."""
    target = Path(target)
    backup = target.parent / 'backup'
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    if target.exists():
        target.rename(backup)
    try:
        shutil.move(str(staged), str(target))
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        if backup.exists():
            backup.rename(target)
        raise
    return backup


def install_archive(archive, version, target=None):
    """Install a downloaded archive and record it in the manifest."""
    target = Path(target or data_dir())
    target.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='tw1gss-stage-', dir=str(target)))
    try:
        extract(archive, staging)
        _move_into_place(staging, install_dir(target))
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    manifest = read_manifest(target)
    manifest.update({'version': version, 'archive': Path(archive).name})
    write_manifest(manifest, target)
    return install_dir(target)


# ---------------------------------------------------------------- shortcuts

def _shortcut_dirs():
    home = Path.home()
    dirs = []
    if sys.platform.startswith('win'):
        script = Path(os.environ.get('APPDATA', home / 'AppData/Roaming')) / 'Microsoft/Windows/Start Menu/Programs'
        dirs.append(script)
    elif sys.platform == 'darwin':
        dirs.append(home / 'Applications')
    else:
        dirs.append(home / '.local/share/applications')
    return dirs


def _launch_command():
    if getattr(sys, 'frozen', False):
        return [sys.executable]
    return [sys.executable, str(Path(__file__).resolve())]


def create_shortcuts(target=None, desktop=False):
    """Create menu (and optionally desktop) entries; returns written files."""
    exe = executable_path(target)
    if not exe.exists():
        raise updater.UpdateError('Сначала установите Tw1gss в выбранную папку')
    directories = list(_shortcut_dirs())
    if desktop and (Path.home() / 'Desktop').is_dir():
        directories.append(Path.home() / 'Desktop')
    written = []
    for directory in directories:
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        if sys.platform == 'darwin':
            link = directory / f'{APP_NAME}.command'
            link.write_text(f'#!/bin/sh\nexec "{exe}"\n', encoding='utf-8')
            link.chmod(0o755)
        elif sys.platform.startswith('win'):
            link = directory / f'{APP_NAME}.url'
            link.write_text('[InternetShortcut]\nURL=file:///' + str(exe).replace('\\', '/') + '\n',
                            encoding='utf-8')
        else:
            link = directory / 'tw1gss.desktop'
            link.write_text(
                '[Desktop Entry]\nType=Application\nName=Tw1gss\n'
                f'Exec="{exe}"\nTerminal=false\nCategories=Network;\n', encoding='utf-8')
            link.chmod(0o755)
        written.append(link)
    return written


def launch(target=None):
    exe = executable_path(target)
    if not exe.exists():
        raise updater.UpdateError('Приложение не установлено')
    subprocess.Popen([str(exe)], cwd=str(exe.parent))
    return exe


# ---------------------------------------------------------------- silent mode

def silent_run(target=None, opener=None, log=print):
    """Check for an update and install it; used by ``--silent`` and CI."""
    current = installed_version(target) or '0.0.0'
    log(f'Установленная версия: {current}')
    try:
        release = updater.check_for_update(current)
        if release is None:
            log('Обновлений нет.')
            return False
        log(f'Доступна версия {release["version"]}, скачиваем…')
        with tempfile.TemporaryDirectory(prefix='tw1gss-update-') as work:
            archive, digest = updater.download_release(release, work, opener)
            install_archive(archive, release['version'], target)
    except (updater.UpdateError, OSError) as exc:
        log(f'Не удалось установить обновление: {exc}')
        return False
    log(f'Обновлено до {release["version"]} (SHA-256 {digest or "нет в файле сумм"}).')
    return True


# ---------------------------------------------------------------- graphical

if tk is not None:
    class SetupApp(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title('Tw1gss Setup')
            self.geometry('720x520')
            self.minsize(660, 470)
            self.configure(bg=BG)
            self.target = data_dir()
            self.release = None
            self.busy = False
            self.messages = []
            self.build()

        # -- widgets ---------------------------------------------------------
        def label(self, parent, text='', size=10, color=TEXT, bold=False, **kwargs):
            return tk.Label(parent, text=text, font=(FONT, size, 'bold' if bold else 'normal'),
                            fg=color, bg=parent['bg'], anchor='w', justify='left', **kwargs)

        def button(self, parent, text, command, primary=False):
            bg, fg = (ACCENT, DARK) if primary else ('#2d0a52', TEXT)
            return tk.Button(parent, text=text, command=command, font=(FONT, 10, 'bold'),
                             bg=bg, fg=fg, activebackground='#e0aaff' if primary else '#4a1080',
                             activeforeground=fg, relief='flat', borderwidth=0,
                             padx=15, pady=8, cursor='hand2', highlightthickness=0)

        def card(self, parent):
            frame = tk.Frame(parent, bg=SURFACE, highlightthickness=1, highlightbackground=BORDER)
            frame.pack(fill='x', pady=(0, 12))
            inner = tk.Frame(frame, bg=SURFACE, padx=18, pady=14)
            inner.pack(fill='x')
            return inner

        def build(self):
            head = tk.Frame(self, bg=BG)
            head.pack(fill='x', padx=24, pady=(20, 10))
            self.label(head, 'TW1GSS  /  SETUP', 8, ACCENT, bold=True).pack(anchor='w')
            self.label(head, 'Установка и обновление', 22, TEXT, bold=True).pack(anchor='w', pady=(4, 0))
            self.label(head, 'Портативная установка в домашнюю папку, без системных служб.', 9, MUTED).pack(anchor='w')

            column = tk.Frame(self, bg=BG)
            column.pack(fill='x', padx=24)
            inner = self.card(column)
            self.label(inner, '01  /  ПАПКА', 8, ACCENT, bold=True).pack(anchor='w')
            row = tk.Frame(inner, bg=SURFACE)
            row.pack(fill='x', pady=(6, 0))
            self.path_var = tk.StringVar(value=str(self.target))
            entry = tk.Entry(row, textvariable=self.path_var, font=(FONT, 10), bg=FIELD, fg=TEXT,
                             insertbackground=TEXT, relief='flat', highlightthickness=1,
                             highlightbackground=BORDER)
            entry.pack(side='left', fill='x', expand=True, ipady=7)
            self.button(row, 'Обзор…', self.choose_folder).pack(side='left', padx=(8, 0))

            inner = self.card(column)
            self.label(inner, '02  /  ВЕРСИИ', 8, ACCENT, bold=True).pack(anchor='w')
            self.local_var = tk.StringVar(value=self.version_text())
            self.remote_var = tk.StringVar(value='Нажмите «Проверить обновления».')
            self.label(inner, size=11, color=TEXT, bold=True, textvariable=self.local_var).pack(anchor='w', pady=(6, 2))
            self.label(inner, size=9, color=MUTED, textvariable=self.remote_var, wraplength=600).pack(anchor='w')

            inner = self.card(column)
            self.label(inner, '03  /  ДЕЙСТВИЯ', 8, ACCENT, bold=True).pack(anchor='w')
            actions = tk.Frame(inner, bg=SURFACE)
            actions.pack(fill='x', pady=(8, 0))
            self.check_button = self.button(actions, 'Проверить обновления', self.check_thread, primary=True)
            self.check_button.pack(side='left')
            self.install_button = self.button(actions, 'Установить / обновить', self.install_thread)
            self.install_button.pack(side='left', padx=8)
            self.shortcut_button = self.button(actions, 'Создать ярлыки', self.shortcuts)
            self.shortcut_button.pack(side='left')
            self.launch_button = self.button(actions, 'Запустить Tw1gss', self.run_app)
            self.launch_button.pack(side='left', padx=8)

            self.progress = ttk.Progressbar(self, maximum=100, mode='determinate')
            self.progress.pack(fill='x', padx=24, pady=(6, 0))
            log_frame = tk.Frame(self, bg=SURFACE, highlightthickness=1, highlightbackground=BORDER)
            log_frame.pack(fill='both', expand=True, padx=24, pady=12)
            self.log_widget = tk.Text(log_frame, height=7, bg=SURFACE, fg=MUTED, bd=0,
                                      font=('Consolas', 9), wrap='word', state='disabled')
            self.log_widget.pack(fill='both', expand=True, padx=10, pady=8)
            self.log('Готово. Порт, настройки и данные Твигса при обновлении не затрагиваются.')
            self.after(400, self.check_thread)

        # -- helpers ---------------------------------------------------------
        def version_text(self):
            current = installed_version(self.target)
            if current:
                return f'Установлено: {current}'
            return 'Tw1gss ещё не установлен в этой папке'

        def log(self, message):
            self.messages.append(message)
            if hasattr(self, 'log_widget'):
                self.log_widget.config(state='normal')
                self.log_widget.insert('end', message + '\n')
                self.log_widget.see('end')
                self.log_widget.config(state='disabled')

        def set_busy(self, busy):
            self.busy = busy
            state = 'disabled' if busy else 'normal'
            for button in (self.check_button, self.install_button, self.shortcut_button, self.launch_button):
                button.config(state=state)

        def progress_cb(self, fraction, length=None):
            self.progress['value'] = max(0, min(100, fraction * 100))

        def choose_folder(self):
            chosen = filedialog.askdirectory(initialdir=str(self.target.parent))
            if chosen:
                self.path_var.set(chosen)
                self.target = Path(chosen)
                self.local_var.set(self.version_text())

        def check_thread(self):
            if self.busy:
                return
            self.target = Path(self.path_var.get())
            self.set_busy(True)
            self.remote_var.set('Проверяем GitHub Releases…')
            def work():
                try:
                    release = updater.check_for_update(installed_version(self.target) or '0.0.0')
                    message = ('Обновлений нет — установлена свежая версия.' if release is None
                               else f'Доступна версия {release["version"]}. Файл: '
                                    f'{(release.get("asset") or {}).get("name", "нет для этой системы")}')
                except updater.UpdateError as exc:
                    release, message = None, str(exc)
                self.after(0, lambda: self.finish_check(release, message))
            threading.Thread(target=work, daemon=True).start()

        def finish_check(self, release, message):
            self.set_busy(False)
            self.release = release
            self.remote_var.set(message)
            self.local_var.set(self.version_text())
            self.log(message)

        def install_thread(self):
            if self.busy:
                return
            self.target = Path(self.path_var.get())
            release = self.release
            self.set_busy(True)
            self.progress['value'] = 0
            if release is None:
                self.log('Сначала выберите выпуск кнопкой «Проверить обновления».')
                self.set_busy(False)
                return
            def work():
                try:
                    with tempfile.TemporaryDirectory(prefix='tw1gss-update-') as work_dir:
                        archive, digest = updater.download_release(
                            release, work_dir, progress=lambda f, n=None: self.after(0, self.progress_cb, f, n))
                        self.log(f'Скачано: {archive.name} (SHA-256 {digest[:12] + "…" if digest else "не указан"})')
                        install_archive(archive, release['version'], self.target)
                    result = (f'Установлена версия {release["version"]}.', True)
                except (updater.UpdateError, OSError, zipfile.BadZipFile, tarfile.TarError) as exc:
                    result = (f'Ошибка установки: {exc}', False)
                self.after(0, lambda: self.finish_install(*result))
            threading.Thread(target=work, daemon=True).start()

        def finish_install(self, message, success):
            self.set_busy(False)
            self.progress['value'] = 100 if success else 0
            self.local_var.set(self.version_text())
            self.log(message)
            if success:
                try:
                    written = create_shortcuts(self.target)
                    self.log('Ярлыки: ' + ', '.join(str(item) for item in written))
                except OSError as exc:
                    self.log('Не удалось создать ярлыки: ' + str(exc))

        def shortcuts(self):
            self.target = Path(self.path_var.get())
            try:
                written = create_shortcuts(self.target, desktop=True)
            except OSError as exc:
                messagebox.showerror('Ярлыки', str(exc), parent=self)
                return
            self.log('Ярлыки: ' + ', '.join(str(item) for item in written))

        def run_app(self):
            self.target = Path(self.path_var.get())
            try:
                launch(self.target)
            except (updater.UpdateError, OSError) as exc:
                messagebox.showerror('Запуск', str(exc), parent=self)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Tw1gss PC Setup')
    parser.add_argument('--silent', action='store_true', help='install or update without a window')
    parser.add_argument('--check', action='store_true', help='only report whether an update exists')
    parser.add_argument('--target', help='install folder (default: ~/.tw1gss)')
    options = parser.parse_args(argv)
    target = Path(options.target) if options.target else data_dir()
    if options.check:
        release = updater.check_for_update(installed_version(target) or '0.0.0')
        print(release['version'] if release else 'up to date')
        return 0
    if options.silent:
        return 0 if silent_run(target) else 1
    app = SetupApp()
    app.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
