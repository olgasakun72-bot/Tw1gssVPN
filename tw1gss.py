"""Tw1gss DPI: desktop interface for a local experimental SOCKS5 proxy."""
import http.client
import copy
import math
import time
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import twigs_state
import observer
import privacy_text
import local_assistant
import i18n
from pet_personality import Personality
import json
from twigs_panel import TwigsPanel
from desktop_pet import DesktopPet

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


class DisplayVar(tk.StringVar):
    def __init__(self, translate, **kwargs):
        self.translate = translate
        if 'value' in kwargs:
            kwargs['value'] = translate(kwargs['value'])
        super().__init__(**kwargs)

    def set(self, value):
        super().set(self.translate(value))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Tw1gss')
        self.geometry('1080x740')
        self.minsize(900, 650)
        self.configure(bg=BG)
        self.proxy = None
        self.pending_proxy = None
        self.start_results = queue.Queue()
        self.closing = threading.Event()
        self.active_port = None
        self.active_preset = None
        self.ready = False
        self.checking = False
        self.results = queue.Queue()
        self.generation = 0
        self.twigs = twigs_state.load()
        if sys.platform != 'win32':
            self.twigs['observe'] = False  # observation has only a Windows implementation
        values = load_settings()
        self.language = values.get('language', 'ru')
        self.catalog = i18n.load_catalog(self.language)
        self.twigs_window = None
        self.desktop_pet_window = None
        self.desktop_suppressed = False
        self.panel_hidden_by_minimize = False
        self.theme_colors = dict(twigs_state.DEFAULT['colors'])
        self.observation_queue = queue.Queue()
        self.observation_generation = 0
        self.observation_busy = False
        self.current_snapshot = ''
        self.last_snapshot = ''
        self.last_observation_time = 0
        self.last_reaction_time = 0
        self.last_reaction_signature = None
        self.reaction_busy = False
        self.personality_revision = 0
        self.pet_personality = Personality()
        self.pet_ai_results = queue.Queue()
        self.pet_ai_busy = False
        self.pet_ai_generation = 0
        self.last_pet_ai_time = 0
        self.pet_reaction = tk.StringVar(value='Твигс рядом.')
        self.animation_phase = 0
        self.page_generation = 0
        self.nav_buttons = {}
        self.pages = {}
        if values['preset'] not in PROFILES:
            values['preset'] = DEFAULTS['preset']
        self.port = tk.StringVar(value=values['port'])
        self.preset = tk.StringVar(value=values['preset'])
        self.url = tk.StringVar(value=values['url'])
        current_label = next((label for label, code in i18n.LANGUAGES.items() if code == self.language), 'Русский')
        self.language_choice = tk.StringVar(value=current_label)
        self.saved_settings = self.settings_values()
        self.status = DisplayVar(self.tr, value='Прокси выключен')
        self.status_hint = DisplayVar(self.tr, value='Запустите прокси, затем подключите к нему браузер.')
        self.address = DisplayVar(self.tr, value='Нет активного адреса')
        self.profile_display = DisplayVar(self.tr, value='Не запущен')
        self.sidebar_status = DisplayVar(self.tr, value='ОСТАНОВЛЕН')
        self.result = DisplayVar(self.tr, value='Запустите прокси, чтобы проверить HTTPS-сайт.')
        self.settings_note = DisplayVar(self.tr, value='Изменения применятся при запуске прокси.')
        self.profile_description = DisplayVar(self.tr, value=PROFILE_DESCRIPTIONS.get(self.preset.get(), ''))
        self.asset_base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
        try:
            self.pet_image = tk.PhotoImage(file=str(self.asset_base / 'assets' / 'twigs.png')).subsample(2, 2)
        except tk.TclError:
            self.pet_image = tk.PhotoImage(width=1, height=1)
        self.configure_styles()
        self.build_ui()
        self.port.trace_add('write', self.settings_changed)
        self.preset.trace_add('write', self.settings_changed)
        self.show_page('overview')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<Unmap>', self.on_root_window_change, add='+')
        self.bind('<Map>', self.on_root_window_change, add='+')
        self.after(200, self.poll)
        self.after(60000, self.pet_tick)
        self.after(2000, self.poll_observation)
        self.update_twigs_visibility()
        self.after(50, lambda: self.set_theme(self.twigs['theme'], persist=False))
        if self.twigs['splash']:
            self.withdraw()
            self.after(0, self.show_splash)
        else:
            self.after(400, self.show_terms)

    def tr(self, text):
        return i18n.translate(text, self.catalog)

    def configure_styles(self):
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('TFrame', background=SURFACE)
        style.configure('TLabel', background=SURFACE, foreground=TEXT, font=(FONT, 10))
        style.configure('TButton', background='#30403e', foreground=TEXT, font=(FONT, 10), padding=6)
        style.map('TButton', background=[('active', '#405650')], foreground=[('disabled', MUTED)])
        style.configure('TCheckbutton', background=SURFACE, foreground=TEXT, font=(FONT, 10))
        style.map('TCheckbutton', background=[('active', SURFACE)])
        style.configure('TNotebook', background=BG, borderwidth=0)
        style.configure('TNotebook.Tab', background=SURFACE, foreground=TEXT, padding=(12, 8))
        style.map('TNotebook.Tab', background=[('selected', '#3b5048')])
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
        label = tk.Label(parent, text=self.tr(text), font=(FONT, size, 'bold' if bold else 'normal'),
                         fg=color, bg=bg or parent['bg'], anchor='w', justify='left', **kwargs)
        if max_wrap:
            def resize(event):
                if event.widget is parent:
                    label.configure(wraplength=max(80, min(max_wrap, event.width - 12)))
            parent.bind('<Configure>', resize, add='+')
        return label

    def button(self, parent, text, command, primary=False, **kwargs):
        bg, fg = (ACCENT, DARK) if primary else ('#30403e', TEXT)
        widget = tk.Button(parent, text=self.tr(text), command=command, font=(FONT, 10, 'bold'),
                           bg=bg, fg=fg, activebackground='#cee9ac' if primary else '#3d514e',
                           activeforeground=fg, disabledforeground='#789087',
                           relief='flat', borderwidth=0, padx=15, pady=9,
                           cursor='hand2', highlightthickness=0, **kwargs)
        previous = [None]
        def enter(event):
            if self.twigs['motion'] and str(widget['state']) != 'disabled':
                previous[0] = widget.cget('bg')
                rgb = widget.winfo_rgb(previous[0])
                rgb = tuple(min(255, int(c / 257 * 1.12)) for c in rgb)
                widget.config(bg='#%02x%02x%02x' % rgb)
        def leave(event):
            if previous[0] is not None:
                widget.config(bg=previous[0])
                previous[0] = None
        widget.bind('<Enter>', enter, add='+')
        widget.bind('<Leave>', leave, add='+')
        return widget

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
        self.brand_image = self.pet_image.subsample(2, 2)
        tk.Label(brand, image=self.brand_image, bg=SIDE, borderwidth=0).pack(anchor='w')
        self.iconphoto(True, self.brand_image)
        self.label(brand, 'TW1GSS', 16, TEXT, True).pack(anchor='w', pady=(8, 0))
        self.label(brand, 'LOCAL CONNECTION TOOL', 8, MUTED, True).pack(anchor='w', pady=(2, 0))
        self.label(sidebar, 'МЕНЮ', 8, DIM, True).pack(anchor='w', padx=24, pady=(0, 8))
        for key, name in [('overview', '01    Обзор'), ('settings', '02    Настройки'), ('help', '03    Подключение'), ('twigs', '04    Твигс')]:
            button = tk.Button(sidebar, text=self.tr(name), command=lambda k=key: self.open_twigs() if k == 'twigs' else self.show_page(k), anchor='w',
                               font=(FONT, 10, 'bold'), relief='flat', borderwidth=0,
                               padx=23, pady=12, cursor='hand2', highlightthickness=0)
            button.pack(fill='x', pady=1)
            self.nav_buttons[key] = button
        foot = tk.Frame(sidebar, bg=SIDE)
        foot.pack(side='bottom', fill='x', padx=23, pady=25)
        tk.Frame(foot, height=1, bg=BORDER).pack(fill='x', pady=(0, 14))
        self.label(foot, size=8, color=MUTED, bold=True, textvariable=self.sidebar_status).pack(anchor='w')
        self.label(foot, 'Локальный SOCKS5', 9, DIM).pack(anchor='w', pady=(4, 0))
        self.observation_label = self.label(foot, 'НАБЛЮДЕНИЕ ВКЛЮЧЕНО', 8, AMBER, True)
        if self.twigs['observe']:
            self.observation_label.pack(anchor='w', pady=(8, 0))
        if self.language == 'en':
            self.label(foot, 'English preview: privacy notices, pet and some messages remain in Russian.', 8, AMBER, wraplength=155).pack(anchor='w', pady=(6, 0))
        self.pet_footer = self.label(foot, size=9, color=MUTED, textvariable=self.pet_reaction, wraplength=155)
        if self.twigs['pet_enabled']:
            self.pet_footer.pack(anchor='w', pady=(10, 0))

        content = tk.Frame(self, bg=BG)
        content.pack(side='left', fill='both', expand=True, padx=32, pady=25)
        for key in ('overview', 'settings', 'help'):
            self.pages[key] = tk.Frame(content, bg=BG)
        self.build_overview(self.pages['overview'])
        self.build_settings(self.pages['settings'])
        self.build_help(self.pages['help'])

    def show_page(self, key):
        self.page_generation += 1
        for name, page in self.pages.items():
            page.pack_forget()
            selected = name == key
            self.nav_buttons[name].config(bg='#2b3a37' if selected else SIDE,
                                          fg=ACCENT if selected else MUTED,
                                          activebackground='#2b3a37', activeforeground=ACCENT)
        self.pages[key].pack(fill='both', expand=True)
        if self.twigs['motion']:
            self.animate_page(self.pages[key], self.page_generation)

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
        self.label(top, 'SOCKS5  /  TCP + UDP', 8, DIM, True).pack(side='right')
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
        size = 8 + (3 * (1 + math.sin(self.animation_phase * math.pi / 12)) if running and self.twigs['motion'] else 0)
        self.indicator.create_oval(22-size, 22-size, 22+size, 22+size, fill=color, outline='')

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
        self.button(page, 'Оформление, звуки и Твигс  →', self.open_preferences).pack(anchor='w', pady=(10, 0))
        language_row = tk.Frame(page, bg=BG)
        language_row.pack(anchor='w', pady=(8, 0))
        self.label(language_row, 'Язык / Language:', 9, MUTED).pack(side='left', padx=(0, 8))
        language_box = ttk.Combobox(language_row, textvariable=self.language_choice,
                                    values=list(i18n.LANGUAGES), state='readonly', width=18)
        language_box.pack(side='left')
        language_box.bind('<<ComboboxSelected>>', self.settings_changed)
        self.label(language_row, 'Сохраните и перезапустите / Save and restart', 8, MUTED).pack(side='left', padx=8)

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
        self.label(inner, ('Скопируйте команду и вставьте её в Win + R. Откроется отдельный профиль без ваших закладок. Путь к Brave в команде стандартный и может отличаться.' if sys.platform == 'win32' else 'Команда для Brave доступна только в Windows. Настройте SOCKS5 вручную в поддерживающем его приложении.'), 10, MUTED, wraplength=640).pack(anchor='w')
        self.brave_button = self.button(inner, 'Скопировать команду для Brave', self.copy_brave, state='disabled')
        self.brave_button.pack(anchor='w', pady=(12, 0))
        self.label(page, 'Для отключения верните настройки Firefox и остановите прокси. Отдельное окно Brave можно просто закрыть.', 9, MUTED, wraplength=690).pack(anchor='w', pady=(14, 0))

    def settings_values(self):
        return {'port': self.port.get().strip(), 'preset': self.preset.get(), 'url': self.url.get().strip(),
                'language': i18n.LANGUAGES.get(self.language_choice.get(), 'ru')}

    def settings_changed(self, *args):
        self.profile_description.set(PROFILE_DESCRIPTIONS.get(self.preset.get(), ''))
        current = self.settings_values()
        changed = any(current[key] != self.saved_settings[key] for key in ('port', 'preset', 'language'))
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
            self.copy_address_button.config(text=self.tr('Скопировано'))
            self.copy_help_button.config(text=self.tr('Скопировано'))
            self.after(2500, self.reset_copy_labels)

    def reset_copy_labels(self):
        self.copy_address_button.config(text=self.tr('Копировать'))
        self.copy_help_button.config(text=self.tr('Копировать адрес'))
        self.brave_button.config(text=self.tr('Скопировать команду для Brave'))

    def copy_brave(self):
        if self.ready and self.copy_text(brave_command(self.active_port)):
            self.brave_button.config(text=self.tr('Команда скопирована'))
            self.after(2500, self.reset_copy_labels)

    def toggle_proxy(self):
        if self.proxy is not None:
            self.stop_proxy()
        else:
            self.start_proxy()

    def start_proxy(self):
        if self.proxy is not None or self.pending_proxy is not None:
            return
        values = self.settings_values()
        try:
            port = parse_port(values['port'])
            if values['preset'] not in PROFILES:
                raise ValueError('Выберите стратегию в настройках.')
            save_settings(values)
            self.saved_settings = values
            proxy = ProxyServer(port, values['preset'])
        except (ValueError, OSError, TimeoutError, RuntimeError) as exc:
            self.play_sound('error')
            messagebox.showerror('Не удалось запустить прокси', start_error_message(exc, values['port']), parent=self)
            return
        self.pending_proxy = proxy
        self.primary_button.config(text=self.tr('Запуск…'), state='disabled')
        self.status.set('Запускаем прокси…')
        self.status_hint.set('Ожидаем запуска локального сервера.')
        self.lock_settings(True)
        def work():
            error = None
            try:
                proxy.start()
            except Exception as exc:
                error = exc
            if self.closing.is_set():
                proxy.stop()
            else:
                self.start_results.put((proxy, values, port, error))
        threading.Thread(target=work, daemon=True).start()

    def finish_start(self, proxy, values, port, error):
        if self.pending_proxy is not proxy:
            proxy.stop()
            return
        self.pending_proxy = None
        self.primary_button.config(state='normal')
        if error is not None:
            self.lock_settings(False)
            self.status.set('Прокси выключен')
            self.status_hint.set('Проверьте порт или попробуйте другой.')
            self.primary_button.config(text=self.tr('Запустить прокси'))
            self.draw_indicator(False)
            self.play_sound('error')
            self.react_pet('proxy_error')
            messagebox.showerror('Не удалось запустить прокси', start_error_message(error, port), parent=self)
            return
        self.proxy = proxy
        self.active_port = port
        self.active_preset = values['preset']
        self.address.set(f'{HOST}:{port}')
        self.profile_display.set(values['preset'])
        self.generation += 1
        self.ready = True
        self.primary_button.config(text=self.tr('Остановить прокси'))
        for button in (self.copy_address_button, self.copy_help_button):
            button.config(state='normal')
        if sys.platform == 'win32':
            self.brave_button.config(state='normal')
        self.check_button.config(state='normal' if not self.checking else 'disabled')
        self.lock_settings(True)
        self.status.set('Прокси работает')
        self.sidebar_status.set('ПРОКСИ ЗАПУЩЕН')
        self.status_hint.set('Подключите браузер к активному адресу ниже.')
        self.status_label.config(fg=ACCENT)
        self.play_sound('on')
        self.react_pet('proxy_on')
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
            self.play_sound('off')
            self.react_pet('proxy_off')
        self.primary_button.config(text=self.tr('Запустить прокси'))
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
        try:
            while True:
                self.finish_start(*self.start_results.get_nowait())
        except queue.Empty:
            pass
        if self.pending_proxy and self.twigs['motion']:
            self.animation_phase = (self.animation_phase + 1) % 24
            self.indicator.delete('all')
            self.indicator.create_arc(3, 3, 41, 41, start=self.animation_phase * 15, extent=110,
                                      outline=ACCENT, style='arc', width=3)
        if self.ready and self.twigs['motion']:
            self.animation_phase = (self.animation_phase + 1) % 24
            self.draw_indicator(True)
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
                    self.react_pet('reply' if success else 'proxy_error')
                    if not success:
                        self.play_sound('error')
                if self.ready:
                    self.check_button.config(state='normal')
        except queue.Empty:
            pass
        try:
            while True:
                token, config, model, text = self.pet_ai_results.get_nowait()
                self.pet_ai_busy = False
                if (token == self.pet_ai_generation and config == self.twigs['personality']
                        and config['ai_phrases'] and model == self.twigs['model'] and text):
                    self.pet_reaction.set(text[:240])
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
        if self.twigs['motion']:
            self.animate_check(self.generation, 0)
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

    def animate_check(self, generation, frame):
        if not self.checking or generation != self.generation:
            return
        self.result.set('Проверяем соединение' + '.' * (frame % 4))
        self.after(300, lambda: self.animate_check(generation, frame + 1))

    def persist_twigs(self):
        try:
            twigs_state.save(self.twigs)
        except OSError as exc:
            # Never silently claim sensitive data or settings were saved.
            messagebox.showerror('Не удалось сохранить данные Твигса', str(exc), parent=self)

    def update_twigs_visibility(self):
        button = self.nav_buttons.get('twigs')
        if button:
            if self.twigs['pet_enabled']:
                button.pack(fill='x', pady=1)
            else:
                button.pack_forget()
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.obs_status.set('Наблюдение доступно только в Windows' if sys.platform != 'win32' else ('Наблюдение включено' if self.twigs['observe'] else 'Наблюдение выключено'))
        if self.twigs['observe']:
            self.observation_label.pack(anchor='w', pady=(8, 0))
        else:
            self.observation_label.pack_forget()
        if self.twigs['pet_enabled']:
            self.pet_footer.pack(anchor='w', pady=(10, 0))
        else:
            self.pet_footer.pack_forget()
        if self.desktop_pet_window:
            if not self.twigs['pet_enabled'] or not self.twigs['desktop_pet']:
                self.hide_desktop_pet()
            else:
                self.desktop_pet_window.refresh()

    def react_pet(self, action):
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.pet_view.react(action)
        if self.desktop_pet_window and self.desktop_pet_window.winfo_exists():
            self.desktop_pet_window.view.react(action)

    def interact_pet(self, action):
        self.pet_ai_generation += 1
        try:
            twigs_state.interact(self.twigs, action)
        except ValueError as exc:
            return str(exc)
        result = self.pet_personality.phrase(action, sleeping=self.twigs['pet'].get('sleeping', False), settings=self.twigs['personality'])
        self.pet_reaction.set(result)
        self.react_pet(action)
        self.persist_twigs()
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.refresh_pet()
        self.maybe_generate_pet_phrase(action)
        return result

    def maybe_generate_pet_phrase(self, action):
        config = copy.deepcopy(self.twigs['personality'])
        model = self.twigs['model']
        now = time.monotonic()
        if not config['ai_phrases'] or not model or self.pet_ai_busy or now - self.last_pet_ai_time < 10:
            return
        self.last_pet_ai_time = now
        self.pet_ai_busy = True
        token = self.pet_ai_generation
        names = {'pet': 'погладили', 'feed': 'покормили', 'treat': 'угостили', 'play': 'поиграли',
                 'dance': 'предложили танцевать', 'sleep': 'уложили спать', 'wake': 'разбудили'}
        event = names[action]
        def work():
            try:
                text = local_assistant.chat(model, [('user', 'Тебя ' + event + '. Ответь одной короткой фразой без кавычек.')], personality=config)
            except Exception:
                text = ''  # The immediate offline phrase remains in place.
            self.pet_ai_results.put((token, config, model, ' '.join(text.split())[:240]))
        threading.Thread(target=work, daemon=True).start()

    def on_root_window_change(self, event):
        if event.widget is self and not self.closing.is_set():
            self.after(150, self.sync_desktop_pet)

    def sync_desktop_pet(self):
        if self.closing.is_set():
            return
        state = self.state()
        if state == 'iconic':
            # Never leave observation running with every indication hidden.
            if self.twigs['observe'] and (not self.twigs['pet_enabled'] or not self.twigs['desktop_pet']):
                self.twigs['observe'] = False
                if self.twigs_window and self.twigs_window.winfo_exists():
                    self.twigs_window.observe_var.set(False)
                self.observation_changed()
                self.persist_twigs()
            if self.twigs_window and self.twigs_window.winfo_exists() and self.twigs_window.state() != 'withdrawn':
                self.twigs_window.withdraw()
                self.panel_hidden_by_minimize = True
            if self.twigs['pet_enabled'] and self.twigs['desktop_pet'] and not self.desktop_suppressed and not self.desktop_pet_window:
                self.desktop_pet_window = DesktopPet(self)
        elif state == 'normal':
            if self.desktop_pet_window:
                self.hide_desktop_pet()
            if self.panel_hidden_by_minimize and self.twigs_window and self.twigs_window.winfo_exists():
                self.twigs_window.deiconify()
            self.panel_hidden_by_minimize = False
            self.desktop_suppressed = False

    def hide_desktop_pet(self):
        desktop, self.desktop_pet_window = self.desktop_pet_window, None
        if desktop:
            self.desktop_suppressed = True
            desktop.destroy()

    def restore_from_desktop(self):
        self.deiconify()
        self.lift()
        self.sync_desktop_pet()

    def open_twigs(self):
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.lift()
        else:
            self.twigs_window = TwigsPanel(self)

    def open_preferences(self):
        self.open_twigs()
        self.twigs_window.tabs.select(self.twigs_window.prefs_tab)

    def observation_changed(self):
        self.observation_generation += 1
        if not self.twigs['observe']:
            self.current_snapshot = ''
            self.last_snapshot = ''
        self.update_twigs_visibility()
        if self.twigs['observe']:
            self.observe_now()

    def observe_now(self):
        if not self.twigs['observe'] or self.observation_busy:
            return
        self.observation_busy = True
        generation = self.observation_generation
        self.last_observation_time = time.monotonic()
        def work():
            try:
                self.observation_queue.put((generation, observer.snapshot(), None))
            except Exception as exc:
                self.observation_queue.put((generation, None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def poll_observation(self):
        try:
            while True:
                generation, data, error = self.observation_queue.get_nowait()
                if isinstance(data, dict) and 'reaction' in data:
                    self.reaction_busy = False
                    if (generation == self.observation_generation and self.twigs['observe'] and not error
                            and data.get('personality') == self.twigs['personality']
                            and data.get('revision') == self.personality_revision):
                        text = str(data['reaction'])[:1000]
                        self.pet_reaction.set('Твигс: ' + text)
                        self.react_pet('reply')
                        self.twigs['chat'].append('Твигс: ' + text)
                        self.twigs['chat'] = self.twigs['chat'][-100:]
                        self.persist_twigs()
                        if self.twigs_window and self.twigs_window.winfo_exists():
                            self.twigs_window.append_chat('Твигс: ' + text, persist=False)
                    continue
                self.observation_busy = False
                if generation != self.observation_generation or not self.twigs['observe']:
                    continue
                if error:
                    if self.twigs_window and self.twigs_window.winfo_exists():
                        self.twigs_window.obs_status.set('Ошибка наблюдения: ' + error)
                    continue
                self.current_snapshot = json.dumps({'media': data.get('media'),
                                                       'titles': data.get('titles', [])[:20],
                                                       'processes': data.get('processes', [])[:40]},
                                                      ensure_ascii=False)[:3000]
                media = data.get('media') or {}
                if media.get('title'):
                    self.pet_reaction.set('Твигс: слушаем ' + str(media['title'])[:55])
                elif self.twigs['pet_enabled']:
                    self.pet_reaction.set('Твигс: я рядом!')
                signature = (media.get('title'), media.get('artist'), tuple(sorted(data.get('titles', []))), tuple(sorted(data.get('processes', []))))
                if (self.twigs['pet_enabled'] and self.twigs.get('auto_react') and self.twigs['model']
                        and signature != self.last_reaction_signature and not self.reaction_busy
                        and time.monotonic() - self.last_reaction_time >= 90):
                    self.last_reaction_signature = signature
                    self.last_reaction_time = time.monotonic()
                    self.reaction_busy = True
                    context, model, token = self.current_snapshot, self.twigs['model'], self.observation_generation
                    personality = copy.deepcopy(self.twigs['personality'])
                    revision = self.personality_revision
                    def react():
                        try:
                            response = local_assistant.chat(model, [('user', 'Коротко прокомментируй контекст. Не выдумывай детали.')], context, personality)
                            self.observation_queue.put((token, {'reaction': response, 'personality': personality, 'revision': revision}, None))
                        except Exception as exc:
                            self.observation_queue.put((token, {'reaction': '', 'personality': personality, 'revision': revision}, str(exc)))
                    threading.Thread(target=react, daemon=True).start()
                if self.current_snapshot != self.last_snapshot:
                    if self.twigs['pet_enabled']:
                        self.react_pet('music' if media.get('title') else 'observe')
                    self.twigs['observations'].append(self.current_snapshot)
                    self.twigs['observations'] = self.twigs['observations'][-100:]
                    self.persist_twigs()
                    self.last_snapshot = self.current_snapshot
                if self.twigs_window and self.twigs_window.winfo_exists():
                    media = data.get('media') or {}
                    self.twigs_window.obs_status.set(f'Наблюдение включено • окон: {len(data["titles"])} • трек: {media.get("title") or "нет данных"}')
        except queue.Empty:
            pass
        if self.twigs['observe'] and not self.observation_busy and time.monotonic() - self.last_observation_time >= 30:
            self.observe_now()
        self.after(1000, self.poll_observation)

    def pet_tick(self):
        if self.twigs['pet_enabled']:
            twigs_state.tick(self.twigs)
            self.persist_twigs()
            if self.twigs_window and self.twigs_window.winfo_exists():
                self.twigs_window.refresh_pet()
        self.after(60000, self.pet_tick)

    def play_sound(self, name):
        if not self.twigs['sound'] or sys.platform != 'win32':
            return
        try:
            import winsound
            winsound.PlaySound(str(self.asset_base / 'assets' / 'sounds' / (name + '.wav')),
                               winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except (OSError, RuntimeError):
            pass

    def animate_page(self, page, generation):
        # A brief text reveal; never delays navigation or changes proxy state.
        labels = []
        def collect(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Label) and child is not self.status_label:
                    try:
                        labels.append((child, child.cget('fg'), child.cget('bg')))
                    except tk.TclError:
                        pass
                collect(child)
        collect(page)
        def frame(step):
            if not self.winfo_exists():
                return
            if generation != self.page_generation:
                for label, foreground, _background in labels:
                    try:
                        label.config(fg=foreground)
                    except tk.TclError:
                        pass
                return
            amount = min(1, step / 5)
            for label, foreground, background in labels:
                try:
                    fg = label.winfo_rgb(foreground)
                    bg = label.winfo_rgb(background)
                    rgb = tuple(int((b * (1 - amount) + f * amount) / 257) for f, b in zip(fg, bg))
                    label.config(fg='#%02x%02x%02x' % rgb)
                except tk.TclError:
                    pass
            if step < 5:
                self.after(25, lambda: frame(step + 1))
        frame(1)

    def set_theme(self, theme, key=None, color=None, persist=True):
        palettes = {
            'Зелёная': {'background': '#11181a', 'surface': '#1b2729', 'text': '#eaf0eb', 'accent': '#b6d690'},
            'Синяя': {'background': '#101825', 'surface': '#1c2b3c', 'text': '#edf4ff', 'accent': '#8fc9ff'},
            'Красная': {'background': '#201417', 'surface': '#342124', 'text': '#fff1f0', 'accent': '#ffaaa0'},
            'Монохромная': {'background': '#171717', 'surface': '#292929', 'text': '#f2f2f2', 'accent': '#d1d1d1'},
        }
        new = dict(self.twigs['colors'] if theme == 'Своя' else palettes.get(theme, palettes['Зелёная']))
        if key and color:
            new[key] = color
        def luminance(hexcolor):
            values = [int(hexcolor[i:i+2], 16) / 255 for i in (1, 3, 5)]
            values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
            return .2126 * values[0] + .7152 * values[1] + .0722 * values[2]
        a, b = sorted((luminance(new['text']), luminance(new['surface'])))
        if key and (b + .05) / (a + .05) < 4.5:
            if not messagebox.askyesno('Низкий контраст', 'Текст может быть плохо виден. Применить цвет? Можно сбросить тему в настройках.', parent=self):
                return
        old = self.theme_colors
        replacements = {old['background'].lower(): new['background'], old['surface'].lower(): new['surface'],
                        old['text'].lower(): new['text'], old['accent'].lower(): new['accent']}
        def recolor(widget):
            for field in ('background', 'foreground', 'activebackground', 'activeforeground', 'highlightbackground', 'highlightcolor', 'insertbackground'):
                try:
                    current = widget.cget(field)
                    if isinstance(current, str) and current.lower() in replacements:
                        widget.configure(**{field: replacements[current.lower()]})
                except tk.TclError:
                    pass
            for child in widget.winfo_children():
                if not isinstance(child, tk.Toplevel):
                    recolor(child)
        self.page_generation += 1
        recolor(self)
        global BG, SURFACE, TEXT, ACCENT
        BG, SURFACE, TEXT, ACCENT = new['background'], new['surface'], new['text'], new['accent']
        self.configure_styles()
        self.theme_colors = new
        self.twigs['theme'] = theme
        self.twigs['colors'] = new
        if persist:
            self.persist_twigs()

    def show_terms(self):
        if self.twigs['terms_seen']:
            return
        window = tk.Toplevel(self)
        window.title('Информация и правила Tw1gss')
        window.geometry('640x480')
        window.transient(self)
        window.grab_set()
        frame = ttk.Frame(window, padding=20)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Добро пожаловать в Tw1gss', font=(FONT, 16, 'bold')).pack(anchor='w')
        text = tk.Text(frame, wrap='word', height=14)
        text.pack(fill='both', expand=True, pady=12)
        def display(value):
            text.config(state='normal')
            text.delete('1.0', 'end')
            text.insert('1.0', value)
            text.config(state='disabled')
        display(privacy_text.SUMMARY)
        row = ttk.Frame(frame)
        row.pack(fill='x')
        ttk.Button(row, text='Полные правила', command=lambda: display(privacy_text.DETAILS)).pack(side='left')
        def finish():
            if self.twigs['observe']:
                self.twigs['observe'] = False
                self.observation_changed()
            self.twigs['terms_seen'] = True
            self.persist_twigs()
            window.destroy()
        ttk.Button(row, text='Продолжить без наблюдения', command=finish).pack(side='right')
        window.protocol('WM_DELETE_WINDOW', finish)

    def show_splash(self):
        splash = tk.Toplevel(self)
        splash.title('Tw1gss')
        splash.configure(bg='#11181a')
        splash.geometry('420x400')
        splash.resizable(False, False)
        splash.protocol('WM_DELETE_WINDOW', lambda: finish())
        canvas = tk.Canvas(splash, width=400, height=300, bg='#11181a', highlightthickness=0)
        canvas.pack(pady=(10, 0))
        image = self.pet_image
        canvas.create_image(200, 130, image=image)
        cover = canvas.create_rectangle(136, 66, 264, 194, fill='#11181a', outline='')
        title = canvas.create_text(200, 235, text='TW1GSS', fill='#eaf0eb', font=(FONT, 24, 'bold'))
        canvas.create_text(200, 268, text='ТВИГС УЖЕ ЗДЕСЬ', fill='#b6d690', font=(FONT, 9, 'bold'))
        self.play_sound('startup')
        done = [False]
        def finish():
            if done[0]:
                return
            done[0] = True
            splash.destroy()
            self.deiconify()
            self.after(250, self.show_terms)
        ttk.Button(splash, text='Пропустить', command=finish).pack(pady=10)
        def frame(n):
            if done[0]:
                return
            if self.twigs['motion']:
                reveal = min(128, int(n * 5.5))
                canvas.coords(cover, 136 + reveal, 66, 264, 194)
                canvas.itemconfigure(title, fill='#%02x%02x%02x' % (180 + n % 50, 210 + n % 35, 180 + n % 50))
            if n >= 50:
                finish()
            else:
                self.after(50, lambda: frame(n + 1))
        if not self.twigs['motion']:
            canvas.delete(cover)
        frame(0)

    def close(self):
        self.closing.set()
        if self.desktop_pet_window:
            self.hide_desktop_pet()
        if self.pending_proxy:
            self.pending_proxy.stop()
            self.pending_proxy = None
        self.persist_twigs()
        if self.proxy:
            self.proxy.stop()
        self.destroy()


if __name__ == '__main__':
    App().mainloop()
