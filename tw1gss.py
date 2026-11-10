"""Tw1gss DPI: local ByeDPI launcher for Windows."""
import http.client
import os
import queue
import socket
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from proxy_check import check_https
from settings import load_settings, parse_port, save_settings, settings_path

HOST = '127.0.0.1'
PRESETS = {
    'Без обхода (проверка прокси)': [],
    'Разделение': ['--split', '1'],
    'Windows: split + disorder': ['--split', '1+s', '--disorder', '3+s'],
    'Авто: disorder + TLS': ['--disorder', '1', '--auto=torst', '--tlsrec', '1+s'],
}

# A restrained, high-contrast palette that works with stock Tk on Windows.
BG = '#111619'
SIDE = '#151d20'
PANEL = '#1c2629'
FIELD = '#10191c'
BORDER = '#304044'
TEXT = '#edf2ee'
MUTED = '#9aadaa'
ACCENT = '#b5d88b'
DARK = '#182319'
AMBER = '#e2bf7e'
FONT = 'Segoe UI'


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Tw1gss DPI')
        self.geometry('1040x720')
        self.minsize(900, 640)
        self.configure(bg=BG)
        self.proc = None
        self.active_port = None
        self.ready = False
        self.checking = False
        self.results = queue.Queue()
        self.generation = 0
        self.nav_buttons = {}
        self.pages = {}
        self.state = 'stopped'
        values = load_settings()
        if values['preset'] not in PRESETS:
            values['preset'] = 'Windows: split + disorder'
        self.executable = tk.StringVar(value=values['executable'])
        self.port = tk.StringVar(value=values['port'])
        self.preset = tk.StringVar(value=values['preset'])
        self.url = tk.StringVar(value=values['url'])
        self.status = tk.StringVar(value='Остановлен')
        self.status_hint = tk.StringVar(value='Прокси не запущен. Трафик не перенаправляется.')
        self.address = tk.StringVar(value='127.0.0.1 : ' + self.port.get())
        self.result = tk.StringVar(value='Пока нет результатов. Введите сайт и запустите проверку.')
        self.configure_styles()
        self.build_ui()
        self.show_page('overview')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.after(200, self.poll)

    def configure_styles(self):
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('DPI.TCombobox', fieldbackground=FIELD, background=PANEL,
                        foreground=TEXT, arrowcolor=TEXT, bordercolor=BORDER,
                        lightcolor=BORDER, darkcolor=BORDER, padding=8)
        style.map('DPI.TCombobox', fieldbackground=[('readonly', FIELD), ('disabled', PANEL)],
                  foreground=[('readonly', TEXT), ('disabled', MUTED)])
        self.option_add('*TCombobox*Listbox.background', FIELD)
        self.option_add('*TCombobox*Listbox.foreground', TEXT)
        self.option_add('*TCombobox*Listbox.selectBackground', '#41564b')

    def label(self, parent, text='', size=10, color=TEXT, bold=False, bg=None, **kwargs):
        return tk.Label(parent, text=text, font=(FONT, size, 'bold' if bold else 'normal'),
                        fg=color, bg=bg or parent['bg'], anchor='w', justify='left', **kwargs)

    def button(self, parent, text, command, primary=False, **kwargs):
        bg, fg = (ACCENT, DARK) if primary else ('#2a383b', TEXT)
        return tk.Button(parent, text=text, command=command, font=(FONT, 10, 'bold'),
                         bg=bg, fg=fg, activebackground='#c8e6a5' if primary else '#384c4f',
                         activeforeground=fg, disabledforeground='#718381',
                         relief='flat', borderwidth=0, padx=16, pady=9,
                         cursor='hand2', highlightthickness=0, **kwargs)

    def entry(self, parent, variable):
        return tk.Entry(parent, textvariable=variable, font=(FONT, 11), bg=FIELD, fg=TEXT,
                        insertbackground=TEXT, relief='flat', highlightthickness=1,
                        highlightbackground=BORDER, highlightcolor=ACCENT, disabledbackground=PANEL,
                        disabledforeground=MUTED)

    def panel(self, parent):
        return tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)

    def build_ui(self):
        sidebar = tk.Frame(self, bg=SIDE, width=206)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        brand = tk.Frame(sidebar, bg=SIDE)
        brand.pack(fill='x', padx=23, pady=(30, 38))
        self.label(brand, 'T /', 18, ACCENT, True).pack(anchor='w')
        self.label(brand, 'TW1GSS', 15, TEXT, True).pack(anchor='w', pady=(6, 0))
        self.label(brand, 'DPI TOOL  /  WINDOWS', 8, MUTED, True).pack(anchor='w', pady=(2, 0))
        self.label(sidebar, 'РАЗДЕЛЫ', 8, MUTED, True).pack(anchor='w', padx=24, pady=(0, 10))
        for key, name in [('overview', '01   Обзор'), ('settings', '02   Настройки'), ('help', '03   Подключение')]:
            button = tk.Button(sidebar, text=name, command=lambda k=key: self.show_page(k), anchor='w',
                               font=(FONT, 10, 'bold'), relief='flat', borderwidth=0,
                               padx=23, pady=12, cursor='hand2', highlightthickness=0)
            button.pack(fill='x', pady=1)
            self.nav_buttons[key] = button
        foot = tk.Frame(sidebar, bg=SIDE)
        foot.pack(side='bottom', fill='x', padx=23, pady=25)
        self.label(foot, 'ЛОКАЛЬНЫЙ ПРОКСИ', 8, MUTED, True).pack(anchor='w')
        self.label(foot, 'Без VPN-сервера', 9, TEXT).pack(anchor='w', pady=(4, 0))

        self.content = tk.Frame(self, bg=BG)
        self.content.pack(side='left', fill='both', expand=True, padx=36, pady=27)
        for key in ('overview', 'settings', 'help'):
            self.pages[key] = tk.Frame(self.content, bg=BG)
        self.build_overview(self.pages['overview'])
        self.build_settings(self.pages['settings'])
        self.build_help(self.pages['help'])

    def show_page(self, key):
        for name, page in self.pages.items():
            page.pack_forget()
            selected = name == key
            self.nav_buttons[name].config(bg='#2b3937' if selected else SIDE,
                                          fg=ACCENT if selected else MUTED,
                                          activebackground='#2b3937', activeforeground=ACCENT)
        self.pages[key].pack(fill='both', expand=True)

    def heading(self, parent, eyebrow, title, subtitle):
        self.label(parent, eyebrow, 8, ACCENT, True).pack(anchor='w', pady=(0, 8))
        self.label(parent, title, 25, TEXT, True).pack(anchor='w')
        self.label(parent, subtitle, 10, MUTED, wraplength=700).pack(anchor='w', pady=(4, 20))

    def build_overview(self, page):
        self.heading(page, 'ПАНЕЛЬ УПРАВЛЕНИЯ', 'Соединение', 'Локальный обход блокировок на основе ByeDPI')
        card = self.panel(page)
        card.pack(fill='x', pady=(0, 16))
        inner = tk.Frame(card, bg=PANEL, padx=22, pady=18)
        inner.pack(fill='x')
        top = tk.Frame(inner, bg=PANEL)
        top.pack(fill='x')
        self.label(top, 'СОСТОЯНИЕ', 8, MUTED, True).pack(side='left')
        self.label(top, 'SOCKS5  /  ЛОКАЛЬНО', 8, MUTED, True).pack(side='right')
        self.status_label = self.label(inner, size=20, color=TEXT, bold=True, textvariable=self.status)
        self.status_label.pack(anchor='w', pady=(9, 0))
        self.label(inner, size=10, color=MUTED, textvariable=self.status_hint, wraplength=620).pack(anchor='w', pady=(2, 14))
        buttons = tk.Frame(inner, bg=PANEL)
        buttons.pack(fill='x')
        self.start_button = self.button(buttons, 'Запустить прокси', self.start_proxy, primary=True)
        self.start_button.pack(side='left')
        self.stop_button = self.button(buttons, 'Остановить', self.stop_proxy, state='disabled')
        self.stop_button.pack(side='left', padx=8)
        self.label(buttons, size=10, color=MUTED, textvariable=self.address).pack(side='right')

        card = self.panel(page)
        card.pack(fill='x')
        inner = tk.Frame(card, bg=PANEL, padx=22, pady=17)
        inner.pack(fill='x')
        self.label(inner, 'ПРОВЕРКА ДОСТУПА', 8, MUTED, True).pack(anchor='w')
        self.label(inner, 'Проверить сайт', 15, TEXT, True).pack(anchor='w', pady=(7, 2))
        self.label(inner, 'HTTPS-запрос пройдёт через запущенный прокси.', 9, MUTED).pack(anchor='w', pady=(0, 10))
        row = tk.Frame(inner, bg=PANEL)
        row.pack(fill='x')
        self.entry(row, self.url).pack(side='left', fill='x', expand=True, ipady=9)
        self.check_button = self.button(row, 'Проверить', self.check, state='disabled')
        self.check_button.pack(side='left', padx=(9, 0))
        self.label(inner, size=9, color=MUTED, textvariable=self.result, wraplength=620).pack(anchor='w', pady=(10, 0))
        self.label(page, 'Не VPN: IP-адрес не скрывается. Настройте браузер отдельно.', 9, MUTED).pack(anchor='w', pady=(16, 0))

    def build_settings(self, page):
        self.heading(page, 'КОНФИГУРАЦИЯ', 'Настройки', 'Изменения применяются при следующем запуске прокси.')
        card = self.panel(page)
        card.pack(fill='x')
        inner = tk.Frame(card, bg=PANEL, padx=22, pady=18)
        inner.pack(fill='x')
        self.label(inner, 'ПРОГРАММА BYEDPI', 8, MUTED, True).pack(anchor='w')
        self.label(inner, 'Путь к ciadpi.exe', 11, TEXT, True).pack(anchor='w', pady=(7, 5))
        row = tk.Frame(inner, bg=PANEL)
        row.pack(fill='x')
        self.path_entry = self.entry(row, self.executable)
        self.path_entry.pack(side='left', fill='x', expand=True, ipady=9)
        self.browse_button = self.button(row, 'Выбрать', self.browse)
        self.browse_button.pack(side='left', padx=(9, 0))
        self.label(inner, 'Скачайте отдельно из официального репозитория ByeDPI.', 9, MUTED).pack(anchor='w', pady=(6, 15))
        columns = tk.Frame(inner, bg=PANEL)
        columns.pack(fill='x')
        left = tk.Frame(columns, bg=PANEL)
        left.pack(side='left', fill='x', expand=True)
        right = tk.Frame(columns, bg=PANEL, width=140)
        right.pack(side='right', fill='x', padx=(18, 0))
        self.label(left, 'Стратегия', 11, TEXT, True).pack(anchor='w', pady=(0, 5))
        self.preset_box = ttk.Combobox(left, textvariable=self.preset, values=list(PRESETS), state='readonly', style='DPI.TCombobox')
        self.preset_box.pack(fill='x', ipady=3)
        self.label(right, 'Порт SOCKS5', 11, TEXT, True).pack(anchor='w', pady=(0, 5))
        self.port_entry = self.entry(right, self.port)
        self.port_entry.pack(fill='x', ipady=9)
        self.label(inner, 'Стратегии работают по-разному в разных сетях. Порт по умолчанию — 1080.', 9, MUTED, wraplength=600).pack(anchor='w', pady=(10, 15))
        self.save_button = self.button(inner, 'Сохранить настройки', self.save_clicked, primary=True)
        self.save_button.pack(anchor='w')
        self.label(page, 'Настройки хранятся только на этом устройстве.', 9, MUTED).pack(anchor='w', pady=(16, 0))

    def build_help(self, page):
        self.heading(page, 'НАЧАЛО РАБОТЫ', 'Подключение браузера', 'Приложение не меняет системные настройки автоматически.')
        card = self.panel(page)
        card.pack(fill='x')
        inner = tk.Frame(card, bg=PANEL, padx=24, pady=20)
        inner.pack(fill='x')
        steps = [
            ('01', 'Подготовьте ByeDPI', 'Скачайте официальный Windows-релиз, распакуйте и выберите ciadpi.exe в настройках.'),
            ('02', 'Запустите прокси', 'Выберите стратегию и нажмите «Запустить прокси» на странице обзора.'),
            ('03', 'Настройте Firefox', 'Настройки → Основные → Настройки сети → Ручная настройка прокси. Укажите SOCKS v5, адрес 127.0.0.1 и выбранный порт. Включите DNS через SOCKS v5.'),
            ('04', 'Чтобы отключиться', 'Верните прежние настройки браузера и остановите прокси.'),
        ]
        for i, (number, title, detail) in enumerate(steps):
            row = tk.Frame(inner, bg=PANEL)
            row.pack(fill='x', pady=(0, 13 if i < len(steps) - 1 else 0))
            self.label(row, number, 10, ACCENT, True, width=4).pack(side='left', anchor='n')
            content = tk.Frame(row, bg=PANEL)
            content.pack(side='left', fill='x', expand=True)
            self.label(content, title, 11, TEXT, True).pack(anchor='w')
            self.label(content, detail, 9, MUTED, wraplength=555).pack(anchor='w', pady=(3, 0))
        self.label(page, 'Подробнее и ссылка на релиз — в README проекта.', 9, MUTED).pack(anchor='w', pady=(16, 0))

    def browse(self):
        path = filedialog.askopenfilename(title='Выберите ciadpi.exe', filetypes=[('Приложения', '*.exe'), ('Все файлы', '*.*')])
        if path:
            self.executable.set(path)

    def settings_values(self):
        return {'executable': self.executable.get().strip().strip('"'), 'port': self.port.get().strip(),
                'preset': self.preset.get(), 'url': self.url.get().strip()}

    def save_clicked(self):
        try:
            values = self.settings_values()
            if values['preset'] not in PRESETS:
                raise ValueError('Выберите стратегию из списка.')
            save_settings(values)
        except (ValueError, OSError) as exc:
            messagebox.showerror('Не удалось сохранить настройки', str(exc), parent=self)
            return False
        self.address.set(f'{HOST} : {parse_port(values["port"])}')
        messagebox.showinfo('Настройки сохранены', f'Настройки сохранены на этом устройстве.\n\n{settings_path()}', parent=self)
        return True

    def lock_settings(self, locked):
        state = 'disabled' if locked else 'normal'
        for widget in (self.path_entry, self.browse_button, self.port_entry, self.save_button):
            widget.config(state=state)
        self.preset_box.config(state='disabled' if locked else 'readonly')

    def start_proxy(self):
        if self.proc is not None:
            return
        values = self.settings_values()
        try:
            port = parse_port(values['port'])
            if values['preset'] not in PRESETS:
                raise ValueError('Выберите стратегию в настройках.')
        except ValueError as exc:
            messagebox.showerror('Проверьте настройки', str(exc), parent=self)
            self.show_page('settings')
            return
        path = values['executable']
        if not os.path.isfile(path):
            messagebox.showerror('Файл не найден', 'Выберите существующий файл ciadpi.exe в настройках.', parent=self)
            self.show_page('settings')
            return
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.bind((HOST, port))
        except OSError:
            messagebox.showerror('Порт занят', f'{HOST}:{port} уже используется. Выберите другой порт.', parent=self)
            self.show_page('settings')
            return
        try:
            save_settings(values)
        except (ValueError, OSError) as exc:
            messagebox.showerror('Не удалось сохранить настройки', str(exc), parent=self)
            return
        args = [path, '--ip', HOST, '--port', str(port)] + PRESETS[values['preset']]
        try:
            self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError as exc:
            messagebox.showerror('Ошибка запуска', str(exc), parent=self)
            return
        self.active_port = port
        self.address.set(f'{HOST} : {port}')
        self.generation += 1
        self.ready = False
        self.deadline = time.monotonic() + 5
        self.start_button.config(state='disabled')
        self.stop_button.config(state='normal')
        self.lock_settings(True)
        self.status.set('Запуск…')
        self.status_hint.set('Ожидаем ответа локального прокси.')
        self.result.set('Пока нет результатов. Введите сайт и запустите проверку.')

    def stop_proxy(self):
        proc = self.proc
        self.proc = None
        self.ready = False
        self.active_port = None
        self.generation += 1
        if proc and proc.poll() is None:
            proc.terminate()
            self.after(500, lambda: self.kill_if_running(proc))
        self.start_button.config(state='normal')
        self.stop_button.config(state='disabled')
        self.check_button.config(state='disabled')
        self.lock_settings(False)
        self.status.set('Остановлен')
        self.status_hint.set('Прокси не запущен. Трафик не перенаправляется.')
        self.status_label.config(fg=TEXT)

    @staticmethod
    def kill_if_running(proc):
        if proc.poll() is None:
            proc.kill()
        proc.wait()

    def poll(self):
        if self.proc:
            code = self.proc.poll()
            if code is not None:
                self.proc = None
                self.ready = False
                self.active_port = None
                self.generation += 1
                self.start_button.config(state='normal')
                self.stop_button.config(state='disabled')
                self.check_button.config(state='disabled')
                self.lock_settings(False)
                self.status.set('Процесс остановлен')
                self.status_hint.set(f'ByeDPI завершился с кодом {code}. Проверьте файл и стратегию.')
                self.status_label.config(fg=AMBER)
            elif not self.ready:
                try:
                    with socket.create_connection((HOST, self.active_port), timeout=0.1):
                        pass
                    self.ready = True
                    self.status.set('Прокси запущен')
                    self.status_hint.set('Настройте браузер вручную, чтобы использовать прокси.')
                    self.status_label.config(fg=ACCENT)
                    self.check_button.config(state='normal' if not self.checking else 'disabled')
                except OSError:
                    if time.monotonic() >= self.deadline:
                        self.stop_proxy()
                        self.status.set('Не удалось запустить')
                        self.status_hint.set('ByeDPI не открыл порт. Проверьте файл и стратегию.')
                        self.status_label.config(fg=AMBER)
        try:
            while True:
                generation, result = self.results.get_nowait()
                self.checking = False
                if generation == self.generation:
                    self.result.set(result)
                if self.ready:
                    self.check_button.config(state='normal')
        except queue.Empty:
            pass
        self.after(200, self.poll)

    def check(self):
        if not self.ready or self.checking:
            return
        self.checking = True
        self.check_button.config(state='disabled')
        self.result.set('Проверяем соединение…')
        url, generation, port = self.url.get(), self.generation, self.active_port
        def run():
            try:
                status, reason = check_https(url, proxy_port=port)
                result = f'HTTPS-ответ: {status} {reason}. Ответ не гарантирует, что сайт доступен полностью.'
            except (OSError, ValueError, UnicodeError, http.client.HTTPException) as exc:
                result = f'Проверка не удалась: {exc}'
            self.results.put((generation, result))
        threading.Thread(target=run, daemon=True).start()

    def close(self):
        proc = self.proc
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        self.destroy()


if __name__ == '__main__':
    App().mainloop()
