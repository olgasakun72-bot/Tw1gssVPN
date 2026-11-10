"""Tw1gss DPI: desktop interface for a local experimental SOCKS5 proxy."""
import http.client
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from engine import HOST, PROFILES, ProxyServer
from proxy_check import check_https
from settings import DEFAULTS, load_settings, parse_port, save_settings
from ui_helpers import brave_command, check_error_message, start_error_message

# A quiet, utility-first palette; status is conveyed in words as well as colour.
BG = '#11181a'
SIDE = '#151e20'
SURFACE = '#1b2729'
FIELD = '#111b1d'
BORDER = '#334346'
TEXT = '#eaf0eb'
MUTED = '#a0b1ac'
DIM = '#728783'
ACCENT = '#b6d690'
DARK = '#172318'
AMBER = '#e8c782'
FONT = 'Segoe UI'

PROFILE_DESCRIPTIONS = {
    'Без обхода': 'Обычный прокси без изменения данных. Подходит для сравнения.',
    'TCP: разделение': 'Разделяет первую отправку TCP. Сеть может объединить части обратно.',
    'TLS: разделение записи': 'Разделяет первую запись TLS. Некоторые серверы её отклоняют.',
    'TCP + TLS': 'Совмещает оба способа. Результат зависит от сайта и сети.',
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Tw1gss DPI')
        self.geometry('1080x740')
        self.minsize(900, 650)
        self.configure(bg=BG)
        self.proxy = None
        self.active_port = None
        self.active_preset = None
        self.ready = False
        self.checking = False
        self.results = queue.Queue()
        self.generation = 0
        self.nav_buttons = {}
        self.pages = {}
        values = load_settings()
        if values['preset'] not in PROFILES:
            values['preset'] = DEFAULTS['preset']
        self.port = tk.StringVar(value=values['port'])
        self.preset = tk.StringVar(value=values['preset'])
        self.url = tk.StringVar(value=values['url'])
        self.saved_settings = self.settings_values()
        self.status = tk.StringVar(value='Прокси выключен')
        self.status_hint = tk.StringVar(value='Запустите прокси, затем подключите к нему браузер.')
        self.address = tk.StringVar(value='Нет активного адреса')
        self.profile_display = tk.StringVar(value='Не запущен')
        self.sidebar_status = tk.StringVar(value='ОСТАНОВЛЕН')
        self.result = tk.StringVar(value='Запустите прокси, чтобы проверить HTTPS-сайт.')
        self.settings_note = tk.StringVar(value='Изменения применятся при запуске прокси.')
        self.profile_description = tk.StringVar(value=PROFILE_DESCRIPTIONS.get(self.preset.get(), ''))
        self.configure_styles()
        self.build_ui()
        self.port.trace_add('write', self.settings_changed)
        self.preset.trace_add('write', self.settings_changed)
        self.show_page('overview')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.after(200, self.poll)

    def configure_styles(self):
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('DPI.TCombobox', fieldbackground=FIELD, background=SURFACE,
                        foreground=TEXT, arrowcolor=TEXT, bordercolor=BORDER,
                        lightcolor=BORDER, darkcolor=BORDER, padding=9)
        style.map('DPI.TCombobox', fieldbackground=[('readonly', FIELD), ('disabled', SURFACE)],
                  foreground=[('readonly', TEXT), ('disabled', MUTED)])
        self.option_add('*TCombobox*Listbox.background', FIELD)
        self.option_add('*TCombobox*Listbox.foreground', TEXT)
        self.option_add('*TCombobox*Listbox.selectBackground', '#41564b')

    def label(self, parent, text='', size=10, color=TEXT, bold=False, bg=None, **kwargs):
        max_wrap = kwargs.get('wraplength')
        label = tk.Label(parent, text=text, font=(FONT, size, 'bold' if bold else 'normal'),
                         fg=color, bg=bg or parent['bg'], anchor='w', justify='left', **kwargs)
        if max_wrap:
            def resize(event):
                if event.widget is parent:
                    label.configure(wraplength=max(80, min(max_wrap, event.width - 12)))
            parent.bind('<Configure>', resize, add='+')
        return label

    def button(self, parent, text, command, primary=False, **kwargs):
        bg, fg = (ACCENT, DARK) if primary else ('#30403e', TEXT)
        return tk.Button(parent, text=text, command=command, font=(FONT, 10, 'bold'),
                         bg=bg, fg=fg, activebackground='#cee9ac' if primary else '#3d514e',
                         activeforeground=fg, disabledforeground='#789087',
                         relief='flat', borderwidth=0, padx=15, pady=9,
                         cursor='hand2', highlightthickness=0, **kwargs)

    def entry(self, parent, variable, **kwargs):
        return tk.Entry(parent, textvariable=variable, font=(FONT, 11), bg=FIELD, fg=TEXT,
                        insertbackground=TEXT, relief='flat', highlightthickness=1,
                        highlightbackground=BORDER, highlightcolor=ACCENT, disabledbackground=SURFACE,
                        disabledforeground=MUTED, **kwargs)

    def panel(self, parent):
        return tk.Frame(parent, bg=SURFACE, highlightthickness=1, highlightbackground=BORDER)

    def build_ui(self):
        sidebar = tk.Frame(self, bg=SIDE, width=202)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        brand = tk.Frame(sidebar, bg=SIDE)
        brand.pack(fill='x', padx=23, pady=(24, 30))
        base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
        try:
            self.brand_image = tk.PhotoImage(file=str(base / 'assets' / 'logo.png')).subsample(5, 5)
            tk.Label(brand, image=self.brand_image, bg=SIDE, borderwidth=0).pack(anchor='w')
            self.iconphoto(True, self.brand_image)
        except tk.TclError:
            self.label(brand, 'T /', 17, ACCENT, True).pack(anchor='w')
        self.label(brand, 'TW1GSS', 16, TEXT, True).pack(anchor='w', pady=(8, 0))
        self.label(brand, 'LOCAL CONNECTION TOOL', 8, MUTED, True).pack(anchor='w', pady=(2, 0))
        self.label(sidebar, 'МЕНЮ', 8, DIM, True).pack(anchor='w', padx=24, pady=(0, 8))
        for key, name in [('overview', '01    Обзор'), ('settings', '02    Настройки'), ('help', '03    Подключение')]:
            button = tk.Button(sidebar, text=name, command=lambda k=key: self.show_page(k), anchor='w',
                               font=(FONT, 10, 'bold'), relief='flat', borderwidth=0,
                               padx=23, pady=12, cursor='hand2', highlightthickness=0)
            button.pack(fill='x', pady=1)
            self.nav_buttons[key] = button
        foot = tk.Frame(sidebar, bg=SIDE)
        foot.pack(side='bottom', fill='x', padx=23, pady=25)
        tk.Frame(foot, height=1, bg=BORDER).pack(fill='x', pady=(0, 14))
        self.label(foot, size=8, color=MUTED, bold=True, textvariable=self.sidebar_status).pack(anchor='w')
        self.label(foot, 'Локальный SOCKS5', 9, DIM).pack(anchor='w', pady=(4, 0))

        content = tk.Frame(self, bg=BG)
        content.pack(side='left', fill='both', expand=True, padx=32, pady=25)
        for key in ('overview', 'settings', 'help'):
            self.pages[key] = tk.Frame(content, bg=BG)
        self.build_overview(self.pages['overview'])
        self.build_settings(self.pages['settings'])
        self.build_help(self.pages['help'])

    def show_page(self, key):
        for name, page in self.pages.items():
            page.pack_forget()
            selected = name == key
            self.nav_buttons[name].config(bg='#2b3a37' if selected else SIDE,
                                          fg=ACCENT if selected else MUTED,
                                          activebackground='#2b3a37', activeforeground=ACCENT)
        self.pages[key].pack(fill='both', expand=True)

    def heading(self, parent, number, title, subtitle):
        header = tk.Frame(parent, bg=BG)
        header.pack(fill='x', pady=(0, 17))
        self.label(header, f'TW1GSS  /  {number}', 8, ACCENT, True).pack(anchor='w')
        self.label(header, title, 24, TEXT, True).pack(anchor='w', pady=(5, 0))
        self.label(header, subtitle, 10, MUTED, wraplength=650).pack(anchor='w', pady=(2, 0))

    def build_overview(self, page):
        self.heading(page, '01', 'Обзор', 'Управление локальным подключением')
        card = self.panel(page)
        card.pack(fill='x', pady=(0, 13))
        inner = tk.Frame(card, bg=SURFACE, padx=22, pady=17)
        inner.pack(fill='x')
        top = tk.Frame(inner, bg=SURFACE)
        top.pack(fill='x')
        self.label(top, 'СОСТОЯНИЕ СОЕДИНЕНИЯ', 8, MUTED, True).pack(side='left')
        self.label(top, 'SOCKS5  /  TCP', 8, DIM, True).pack(side='right')
        status_row = tk.Frame(inner, bg=SURFACE)
        status_row.pack(fill='x', pady=(12, 14))
        self.indicator = tk.Canvas(status_row, width=44, height=44, bg=SURFACE, highlightthickness=0)
        self.indicator.pack(side='left', padx=(0, 13))
        self.draw_indicator(False)
        status_text = tk.Frame(status_row, bg=SURFACE)
        status_text.pack(side='left', fill='x', expand=True)
        self.status_label = self.label(status_text, size=18, color=TEXT, bold=True, textvariable=self.status)
        self.status_label.pack(anchor='w')
        self.label(status_text, size=9, color=MUTED, textvariable=self.status_hint, wraplength=520).pack(anchor='w', pady=(2, 0))
        controls = tk.Frame(inner, bg=SURFACE)
        controls.pack(fill='x')
        self.primary_button = self.button(controls, 'Запустить прокси', self.toggle_proxy, primary=True)
        self.primary_button.pack(side='left')
        self.button(controls, 'Как подключить браузер  →', lambda: self.show_page('help')).pack(side='left', padx=8)
        tk.Frame(inner, height=1, bg=BORDER).pack(fill='x', pady=(16, 12))
        details = tk.Frame(inner, bg=SURFACE)
        details.pack(fill='x')
        endpoint = tk.Frame(details, bg=SURFACE)
        endpoint.pack(side='left', fill='x', expand=True)
        self.label(endpoint, 'АКТИВНЫЙ АДРЕС', 8, DIM, True).pack(anchor='w')
        self.label(endpoint, size=11, color=TEXT, bold=True, textvariable=self.address).pack(anchor='w', pady=(3, 0))
        profile = tk.Frame(details, bg=SURFACE)
        profile.pack(side='left', fill='x', expand=True)
        self.label(profile, 'СТРАТЕГИЯ', 8, DIM, True).pack(anchor='w')
        self.label(profile, size=10, color=TEXT, textvariable=self.profile_display).pack(anchor='w', pady=(4, 0))
        self.copy_address_button = self.button(details, 'Копировать', self.copy_address, state='disabled')
        self.copy_address_button.pack(side='right')

        card = self.panel(page)
        card.pack(fill='x')
        inner = tk.Frame(card, bg=SURFACE, padx=22, pady=15)
        inner.pack(fill='x')
        top = tk.Frame(inner, bg=SURFACE)
        top.pack(fill='x')
        self.label(top, 'Проверка сайта', 14, TEXT, True).pack(side='left')
        self.label(top, 'HTTPS  /  ЧЕРЕЗ ПРОКСИ', 8, MUTED, True).pack(side='right')
        self.label(inner, 'Проверяет ответ и сертификат. Успех не гарантирует обход всех блокировок.', 9, MUTED, wraplength=650).pack(anchor='w', pady=(4, 10))
        row = tk.Frame(inner, bg=SURFACE)
        row.pack(fill='x')
        self.url_entry = self.entry(row, self.url)
        self.url_entry.pack(side='left', fill='x', expand=True, ipady=8)
        self.url_entry.bind('<Return>', lambda event: self.check())
        self.check_button = self.button(row, 'Проверить', self.check, state='disabled')
        self.check_button.pack(side='left', padx=(9, 0))
        self.result_label = self.label(inner, size=9, color=MUTED, textvariable=self.result, wraplength=650)
        self.result_label.pack(anchor='w', pady=(9, 0))
        self.label(page, 'Не VPN: IP-адрес не скрывается. Трафик других программ не перенаправляется автоматически.', 9, MUTED, wraplength=700).pack(anchor='w', pady=(14, 0))

    def draw_indicator(self, running):
        self.indicator.delete('all')
        color = ACCENT if running else DIM
        self.indicator.create_oval(2, 2, 42, 42, outline=BORDER, width=2)
        self.indicator.create_oval(14, 14, 30, 30, fill=color, outline='')

    def build_settings(self, page):
        self.heading(page, '02', 'Настройки', 'Стратегия и порт применяются при следующем запуске')
        card = self.panel(page)
        card.pack(fill='x')
        inner = tk.Frame(card, bg=SURFACE, padx=22, pady=18)
        inner.pack(fill='x')
        self.label(inner, '01  /  СТРАТЕГИЯ', 8, ACCENT, True).pack(anchor='w')
        self.label(inner, 'Способ обработки', 13, TEXT, True).pack(anchor='w', pady=(7, 5))
        self.preset_box = ttk.Combobox(inner, textvariable=self.preset, values=list(PROFILES), state='readonly', style='DPI.TCombobox')
        self.preset_box.pack(fill='x', ipady=3)
        self.label(inner, size=9, color=MUTED, textvariable=self.profile_description, wraplength=620).pack(anchor='w', pady=(7, 0))
        tk.Frame(inner, height=1, bg=BORDER).pack(fill='x', pady=17)
        self.label(inner, '02  /  ПОДКЛЮЧЕНИЕ', 8, ACCENT, True).pack(anchor='w')
        self.label(inner, 'Локальный порт SOCKS5', 13, TEXT, True).pack(anchor='w', pady=(7, 5))
        row = tk.Frame(inner, bg=SURFACE)
        row.pack(fill='x')
        self.port_entry = self.entry(row, self.port, width=12)
        self.port_entry.pack(side='left', ipady=8)
        self.label(row, 'Адрес: 127.0.0.1   ·   По умолчанию: 1080', 9, MUTED).pack(side='left', padx=14)
        self.label(inner, 'Если порт занят, выберите другой и укажите его также в браузере.', 9, MUTED).pack(anchor='w', pady=(8, 17))
        bottom = tk.Frame(inner, bg=SURFACE)
        bottom.pack(fill='x')
        self.save_button = self.button(bottom, 'Сохранить', self.save_clicked, primary=True)
        self.save_button.pack(side='left')
        self.label(bottom, size=9, color=MUTED, textvariable=self.settings_note, wraplength=410).pack(side='left', padx=13)
        self.label(page, 'Настройки хранятся только на этом устройстве.', 9, MUTED).pack(anchor='w', pady=(15, 0))

    def build_help(self, page):
        self.heading(page, '03', 'Подключение', 'Прокси не изменяет системные настройки автоматически')
        card = self.panel(page)
        card.pack(fill='x', pady=(0, 13))
        inner = tk.Frame(card, bg=SURFACE, padx=22, pady=17)
        inner.pack(fill='x')
        self.label(inner, '01  /  FIREFOX', 8, ACCENT, True).pack(anchor='w')
        self.label(inner, 'Ручная настройка SOCKS5', 14, TEXT, True).pack(anchor='w', pady=(6, 5))
        self.label(inner, 'Настройки → Основные → Настройки сети → Настроить. Выберите ручную настройку, укажите адрес и активный порт ниже, выберите SOCKS v5 и включите DNS через SOCKS v5.', 10, MUTED, wraplength=640).pack(anchor='w')
        row = tk.Frame(inner, bg=SURFACE)
        row.pack(fill='x', pady=(13, 0))
        self.label(row, size=11, color=TEXT, bold=True, textvariable=self.address).pack(side='left')
        self.copy_help_button = self.button(row, 'Копировать адрес', self.copy_address, state='disabled')
        self.copy_help_button.pack(side='right')

        card = self.panel(page)
        card.pack(fill='x')
        inner = tk.Frame(card, bg=SURFACE, padx=22, pady=17)
        inner.pack(fill='x')
        self.label(inner, '02  /  BRAVE', 8, ACCENT, True).pack(anchor='w')
        self.label(inner, 'Отдельное тестовое окно', 14, TEXT, True).pack(anchor='w', pady=(6, 5))
        self.label(inner, 'Скопируйте команду и вставьте её в Win + R. Откроется отдельный профиль без ваших закладок. Путь к Brave в команде стандартный и может отличаться.', 10, MUTED, wraplength=640).pack(anchor='w')
        self.brave_button = self.button(inner, 'Скопировать команду для Brave', self.copy_brave, state='disabled')
        self.brave_button.pack(anchor='w', pady=(12, 0))
        self.label(page, 'Для отключения верните настройки Firefox и остановите прокси. Отдельное окно Brave можно просто закрыть.', 9, MUTED, wraplength=690).pack(anchor='w', pady=(14, 0))

    def settings_values(self):
        return {'port': self.port.get().strip(), 'preset': self.preset.get(), 'url': self.url.get().strip()}

    def settings_changed(self, *args):
        self.profile_description.set(PROFILE_DESCRIPTIONS.get(self.preset.get(), ''))
        current = self.settings_values()
        changed = any(current[key] != self.saved_settings[key] for key in ('port', 'preset'))
        self.settings_note.set('Есть несохранённые изменения.' if changed else 'Изменения применятся при запуске прокси.')

    def save_clicked(self):
        try:
            values = self.settings_values()
            if values['preset'] not in PROFILES:
                raise ValueError('Выберите стратегию из списка.')
            save_settings(values)
        except (ValueError, OSError) as exc:
            messagebox.showerror('Не удалось сохранить настройки', str(exc), parent=self)
            return False
        self.saved_settings = values
        self.settings_note.set('Сохранено на этом устройстве.')
        return True

    def lock_settings(self, locked):
        state = 'disabled' if locked else 'normal'
        for widget in (self.port_entry, self.save_button):
            widget.config(state=state)
        self.preset_box.config(state='disabled' if locked else 'readonly')
        self.settings_note.set('Остановите прокси, чтобы изменить настройки.' if locked else 'Изменения применятся при запуске прокси.')

    def copy_text(self, text):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
        except tk.TclError as exc:
            messagebox.showerror('Не удалось скопировать', str(exc), parent=self)
            return False
        return True

    def copy_address(self):
        if self.ready and self.copy_text(f'{HOST}:{self.active_port}'):
            self.copy_address_button.config(text='Скопировано')
            self.copy_help_button.config(text='Скопировано')
            self.after(2500, self.reset_copy_labels)

    def reset_copy_labels(self):
        self.copy_address_button.config(text='Копировать')
        self.copy_help_button.config(text='Копировать адрес')
        self.brave_button.config(text='Скопировать команду для Brave')

    def copy_brave(self):
        if self.ready and self.copy_text(brave_command(self.active_port)):
            self.brave_button.config(text='Команда скопирована')
            self.after(2500, self.reset_copy_labels)

    def toggle_proxy(self):
        if self.proxy is not None:
            self.stop_proxy()
        else:
            self.start_proxy()

    def start_proxy(self):
        if self.proxy is not None:
            return
        values = self.settings_values()
        try:
            port = parse_port(values['port'])
            if values['preset'] not in PROFILES:
                raise ValueError('Выберите стратегию в настройках.')
            save_settings(values)
            self.saved_settings = values
            proxy = ProxyServer(port, values['preset'])
            proxy.start()
        except (ValueError, OSError, TimeoutError, RuntimeError) as exc:
            messagebox.showerror('Не удалось запустить прокси', start_error_message(exc, values['port']), parent=self)
            return
        self.proxy = proxy
        self.active_port = port
        self.active_preset = values['preset']
        self.address.set(f'{HOST}:{port}')
        self.profile_display.set(values['preset'])
        self.generation += 1
        self.ready = True
        self.primary_button.config(text='Остановить прокси')
        for button in (self.copy_address_button, self.copy_help_button, self.brave_button):
            button.config(state='normal')
        self.check_button.config(state='normal' if not self.checking else 'disabled')
        self.lock_settings(True)
        self.status.set('Прокси работает')
        self.sidebar_status.set('ПРОКСИ ЗАПУЩЕН')
        self.status_hint.set('Подключите браузер к активному адресу ниже.')
        self.status_label.config(fg=ACCENT)
        self.draw_indicator(True)
        self.result.set('Введите HTTPS-адрес и нажмите «Проверить».')
        self.result_label.config(fg=MUTED)

    def stop_proxy(self):
        proxy, self.proxy = self.proxy, None
        self.ready = False
        self.active_port = None
        self.active_preset = None
        self.generation += 1
        if proxy:
            proxy.stop()
        self.primary_button.config(text='Запустить прокси')
        for button in (self.copy_address_button, self.copy_help_button, self.brave_button, self.check_button):
            button.config(state='disabled')
        self.reset_copy_labels()
        self.lock_settings(False)
        self.address.set('Нет активного адреса')
        self.profile_display.set('Не запущен')
        self.status.set('Прокси выключен')
        self.sidebar_status.set('ОСТАНОВЛЕН')
        self.status_hint.set('Запустите прокси, затем подключите к нему браузер.')
        self.status_label.config(fg=TEXT)
        self.draw_indicator(False)
        self.result.set('Запустите прокси, чтобы проверить HTTPS-сайт.')
        self.result_label.config(fg=MUTED)

    def poll(self):
        if self.proxy and not self.proxy.is_alive():
            error = self.proxy.error
            self.stop_proxy()
            self.status.set('Прокси остановлен')
            self.status_hint.set(f'Ошибка ядра: {error}' if error else 'Ядро неожиданно остановилось.')
            self.status_label.config(fg=AMBER)
        try:
            while True:
                generation, success, result = self.results.get_nowait()
                self.checking = False
                if generation == self.generation:
                    self.result.set(result)
                    self.result_label.config(fg=ACCENT if success else AMBER)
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
        self.result_label.config(fg=MUTED)
        url, generation, port = self.url.get(), self.generation, self.active_port
        def run():
            try:
                status, reason = check_https(url, proxy_port=port)
                result = f'Получен HTTPS-ответ: {status} {reason}. Проверьте сайт в браузере.'
                success = True
            except (OSError, ValueError, UnicodeError, http.client.HTTPException) as exc:
                result = check_error_message(exc)
                success = False
            self.results.put((generation, success, result))
        threading.Thread(target=run, daemon=True).start()

    def close(self):
        if self.proxy:
            self.proxy.stop()
        self.destroy()


if __name__ == '__main__':
    App().mainloop()
