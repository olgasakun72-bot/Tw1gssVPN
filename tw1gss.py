"""Tw1gss: a modern, adaptive desktop interface for the local SOCKS5 proxy.

Layout at a glance:

    ┌ Tw1gss        (Dynamic Island: server · uptime · speed · Connect) ┐
    │                                                                    │
    │                       one focused page at a time                   │
    │                                                                    │
    └ navigation rail (desktop) or bottom bar (phone) ───────────────────┘

Everything is drawn with canvases and ttk styles from :mod:`theme`, so the same
code renders sharply from a 360 px phone window to an ultrawide monitor, with
no blurred or upscaled bitmaps.
"""
import http.client
import webbrowser
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import i18n
import integrity
import servers as server_catalog
import twigs_state
import updater
from pet_view import PetMixin
from proxy_check import check_https
from settings import DEFAULT_CATALOG, DEFAULTS, load_settings, parse_port, save_settings
from theme import (ACCENT, ACCENT2, ACCENT_DEEP, BG, BORDER, BORDER_SOFT, DANGER, DIM,
                   LIFT, MUTED, OK, StyleBook, SURFACE, SURFACE_ALT, TEXT, breakpoint_for, font,
                   mix, pick_font, rounded_rect, shade)
import privacy_text
from twigs_panel import TwigsPanel
from ui_helpers import brave_command, check_error_message, start_error_message
from widgets import (Card, Drawer, Island, ListRow, Page, Pill, PowerButton, Ring, RoundButton,
                     Segmented, Sparkline, Switch, Toast)
from whitelist import RELAY, RuleError, WhitelistPolicy

from engine import HOST, PROFILES, ProxyServer

PROFILE_DESCRIPTIONS = {
    'Без обхода': 'Обычное соединение без изменения данных. Для сравнения.',
    'TCP: разделение': 'Первая отправка TCP делится на части. Сеть может собрать их обратно.',
    'TLS: разделение записи': 'Делится первая запись TLS. Некоторые серверы её отклоняют.',
    'TCP + TLS': 'Оба способа сразу. Результат зависит от сайта и сети.',
}
SIMPLE_PROFILES = [('Авто', 'TCP + TLS'), ('Прокси', 'Без обхода')]
# Drawer entries. «Сайт» opens the project page, the rest switch pages.
DRAWER = [('home', 'Главная', '●'), ('settings', 'Настройки', '⚙'), ('servers', 'Серверы', '◈'),
          ('site', 'Сайт', '↗')]


class DisplayVar(tk.StringVar):
    def __init__(self, translate, **kwargs):
        self.translate = translate
        if 'value' in kwargs:
            kwargs['value'] = translate(kwargs['value'])
        super().__init__(**kwargs)

    def set(self, value):
        super().set(self.translate(value))


class App(PetMixin, tk.Tk):
    def __init__(self):
        integrity.prefer_packaged_python()
        super().__init__()
        self.title('Tw1gss')
        self.geometry('1040x740')
        self.minsize(360, 560)
        self.configure(bg=BG)
        self.family = pick_font(self)
        self.styles = StyleBook(self, self.family).apply()

        # --- state ---------------------------------------------------------
        self.proxy = None
        self.pending_proxy = None
        self.start_results = queue.Queue()
        self.results = queue.Queue()
        self.closing = threading.Event()
        self.active_port = None
        self.active_preset = None
        self.connected_at = None
        self.ready = False
        self.checking = False
        self.generation = 0
        self.page_generation = 0
        self.page_key = 'home'
        self.layout_mode = 'desktop'
        self.current_page = None
        self.nav_buttons = {}
        self.server_rows = {}
        self.server_map = {'Не выбран': ''}
        self.server_secrets = {}
        self.catalog_busy = False
        self.speed_busy = False
        self.speed_value = 0.0
        self.speed_peak = 0.0

        self.twigs = twigs_state.load()
        if sys.platform != 'win32':
            self.twigs['observe'] = False
        self.twigs_window = None
        self.desktop_pet_window = None
        self.desktop_suppressed = False
        self.panel_hidden_by_minimize = False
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
        self.pet_personality = __import__('pet_personality').Personality()
        self.pet_ai_results = queue.Queue()
        self.pet_ai_busy = False
        self.pet_ai_generation = 0
        self.last_pet_ai_time = 0
        self.pet_reaction = tk.StringVar(value='Твигс рядом.')
        self.theme_colors = {'background': BG, 'surface': SURFACE, 'text': TEXT, 'accent': ACCENT}

        values = load_settings()
        self.language = values.get('language', 'ru')
        self.catalog = i18n.load_catalog(self.language)
        if values['preset'] not in PROFILES:
            values['preset'] = DEFAULTS['preset']
        self.port = tk.StringVar(value=values['port'])
        self.preset = tk.StringVar(value=values['preset'])
        self.url = tk.StringVar(value=values['url'])
        self.mode = tk.StringVar(value='Авто' if values['preset'] == 'TCP + TLS' else 'Прокси')
        self.whitelist_enabled = tk.BooleanVar(value=bool(values.get('whitelist_enabled')))
        self.whitelist_hosts = tk.StringVar(value=values.get('whitelist_hosts', ''))
        self.blocked_hosts = tk.StringVar(value=values.get('blocked_hosts', ''))
        # With no saved catalogue, use the published test relays so a fresh
        # install can connect to another country in one click.
        # A saved catalogue wins; otherwise the published test relays are used.
        self.catalog_url = tk.StringVar(value=(values.get('catalog_url') or
                                               (DEFAULT_CATALOG if not values.get('catalog_seen') else '')))
        self.server_choice = tk.StringVar(value=values.get('server', ''))
        self.chain_choice = tk.StringVar(value=values.get('chain', ''))
        self.search_text = tk.StringVar()
        self.server_list = server_catalog.load_local()
        self.server_labels()
        current_label = next((label for label, code in i18n.LANGUAGES.items() if code == self.language), 'Русский')
        self.language_choice = tk.StringVar(value=current_label)
        self.saved_settings = self.settings_values()

        self.status = tk.StringVar(value='Не подключено')
        self.status_hint = tk.StringVar(value='Выберите сервер в центре сверху и нажмите «Подключиться».')
        self.address = tk.StringVar(value='Нет активного адреса')
        self.profile_display = tk.StringVar(value='Не запущен')
        self.result = tk.StringVar(value='Проверка сайта покажет, работает ли маршрут.')
        self.catalog_status = tk.StringVar(value='Каталог: локальные серверы')
        self.update_status = tk.StringVar(value='Проверяем обновления…')
        self.asset_base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
        try:
            self.pet_image = tk.PhotoImage(file=str(self.asset_base / 'assets' / 'twigs.png'))
        except tk.TclError:
            self.pet_image = tk.PhotoImage(width=1, height=1)

        for variable in (self.port, self.preset, self.whitelist_hosts, self.blocked_hosts,
                         self.catalog_url, self.server_choice, self.chain_choice):
            variable.trace_add('write', self.settings_changed)
        self.build_shell()
        self.show_page('home')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<Unmap>', self.on_root_window_change, add='+')
        self.bind('<Map>', self.on_root_window_change, add='+')
        self.bind('<Escape>', lambda e: self.close_server_picker())
        self.after(120, self.first_paint)
        self.after(200, self.poll)
        self.after(1000, self.speed_tick)
        self.after(60000, self.pet_tick)
        self.after(2000, self.poll_observation)
        self.after(7000, self.check_updates)
        if values.get('catalog_url'):
            self.after(1500, self.refresh_catalog)
        self.update_twigs_visibility()

    # ---------------------------------------------------------------- shell
    def first_paint(self):
        self.apply_layout(self.winfo_width() or 1040, force=True)
        if self.twigs['splash']:
            self.show_splash()
        else:
            self.show_terms()

    def tr(self, text):
        return i18n.translate(text, self.catalog)

    def build_shell(self):
        self.shell = tk.Frame(self, bg=BG)
        self.shell.pack(fill='both', expand=True)
        # the arrow lives in its own slim row so it never covers the island
        self.topbar = tk.Frame(self.shell, bg=BG)
        self.topbar.pack(fill='x', padx=10, pady=(10, 0))
        self.menu_button = tk.Canvas(self.topbar, width=44, height=40, bg=BG,
                                     highlightthickness=0, bd=0, cursor='hand2')
        self.menu_button.pack(side='left')
        self.menu_button.bind('<Button-1>', lambda e: self.toggle_drawer())
        self.menu_button.bind('<Enter>', lambda e: self.paint_menu(True))
        self.menu_button.bind('<Leave>', lambda e: self.paint_menu(False))
        self.drawer = Drawer(self, DRAWER, command=self.on_drawer)
        self.drawer_open = False
        self.status_label = None  # the old sidebar label no longer exists
        self.toast = Toast(self.shell, '')
        self.content = tk.Frame(self.shell, bg=BG)
        self.content.pack(fill='both', expand=True, padx=10, pady=(4, 0))
        self.bind('<Configure>', self.on_resize, add='+')
        self.paint_menu(False)
        self.apply_layout(self.winfo_width() or 1040)

    def paint_menu(self, hover=False):
        canvas = self.menu_button
        canvas.delete('all')
        width = canvas.winfo_width() or 44
        mid = width / 2
        rounded_rect(canvas, 2, 2, width - 2, 38, radius=19,
                     fill=SURFACE_ALT if hover else SURFACE, outline=BORDER)
        colour = ACCENT if self.drawer_open or hover else ACCENT2
        if self.drawer_open:   # «<» points back into the panel
            canvas.create_line(mid + 4, 14, mid - 4, 20, mid + 4, 26,
                               fill=colour, width=2, capstyle='round', joinstyle='round')
        else:                  # «>» invites to open the panel
            canvas.create_line(mid - 4, 14, mid + 4, 20, mid - 4, 26,
                               fill=colour, width=2, capstyle='round', joinstyle='round')

    def toggle_drawer(self, value=None):
        self.drawer_open = (not self.drawer_open) if value is None else bool(value)
        self.paint_menu(False)
        if self.drawer_open:
            height = max(360, self.winfo_height() - 24)
            self.drawer.configure(height=height)
            self.drawer.place(x=0, y=12, height=height)
            self.drawer.lift()
            self.drawer.set_active(self.page_key)
            self.drawer.render()
        else:
            self.drawer.place_forget()

    def on_drawer(self, key):
        self.toggle_drawer(False)
        if key == 'site':
            self.open_site()
            return
        self.show_page(key)

    def open_site(self):
        url = 'https://github.com/olgasakun72-bot/Tw1gssVPN'
        try:
            webbrowser.open(url)
            self.toast_tone('Открываем сайт проекта в браузере.', 'info')
        except Exception:
            self.copy_text(url)
            self.toast_tone('Ссылка скопирована: ' + url, 'info')

    def apply_layout(self, width, force=False):
        if width < 200:
            width = 1040
        mode = breakpoint_for(width)
        if not force and mode == self.layout_mode and getattr(self, '_laid_out', False):
            return
        self.layout_mode = mode
        self._laid_out = True
        self.show_page(self.page_key, force=True)

    def on_resize(self, event):
        if event.widget is self and event.width >= 200:
            self.apply_layout(event.width)
            if self.drawer_open:
                self.toggle_drawer(True)

    def paint_utility(self):
        """Kept for the pet panel: redraws the compact status chip in the drawer footer."""
        if getattr(self, 'drawer', None) is not None:
            try:
                self.drawer.render()
            except tk.TclError:
                pass

    def show_page(self, key, force=False):
        if key not in ('home', 'servers', 'settings', 'help'):
            key = 'home'
        if force or key != self.page_key or self.current_page is None:
            self.page_key = key
            self.page_generation += 1
            if self.current_page is not None:
                self.current_page.destroy()
                self.current_page = None
            self.build_page(key, self.page_generation)
        self.drawer.set_active(key)
        self.island_clear()

    def build_page(self, key, generation=None):
        """(Re)build one page; the island lives on top of the page content."""
        generation = self.page_generation if generation is None else generation
        if self.current_page is not None:
            self.current_page.destroy()
            self.current_page = None
        page = Page(self.content, BG)
        page.pack(fill='both', expand=True)
        pad = 0 if self.layout_mode == 'compact' else 6
        page.body.configure(padx=pad)
        # island first: it always sits at the top centre of the current page
        self.island_holder = tk.Frame(page.body, bg=BG)
        self.island_holder.pack(fill='x', pady=(2, 12))
        self.island = Island(self.island_holder, self)
        self.island.pack(fill='x')
        self.island.set_state(**self.island_state())
        self.island.set_servers(self.server_list)
        builders = {'home': self.build_home, 'servers': self.build_servers,
                    'settings': self.build_settings, 'help': self.build_help}
        builders[key](page.body)
        self.current_page = page
        if self.twigs['motion']:
            self.animate_page(page, generation)

    def island_state(self):
        """Current island snapshot, shared by every page."""
        online = self.ready
        busy = self.pending_proxy is not None
        server = self.selected_server(self.server_choice)
        status = 'on' if online else ('connecting' if busy else 'off')
        return {'status': status,
                'country': (server.country if server else '—') or '—',
                'city': server.city if server else '',
                'server': server.label() if server else 'Сервер не выбран',
                'key': server.key if server else '',
                'uptime': self.uptime_text() if online else '—',
                'speed': Island._format_speed(self.speed_value) if online else '0 КБ/с',
                'route': 'Через сервер' if (online and server) else 'Локально'}

    def island_clear(self):
        """Close the expanded island sheet (used on page switches)."""
        if getattr(self, 'island', None) is not None:
            try:
                if self.island.expanded:
                    self.island.toggle_expanded(False)
            except tk.TclError:
                pass

    def fill_island_servers(self):
        if getattr(self, 'island', None) is not None:
            self.island.set_servers(self.server_list)

    def heading(self, parent, title, subtitle=''):
        holder = tk.Frame(parent, bg=BG)
        holder.pack(fill='x', pady=(4, 14))
        tk.Label(holder, text=title, bg=BG, fg=TEXT, font=font(22, 'bold'), anchor='w').pack(anchor='w')
        if subtitle:
            tk.Label(holder, text=subtitle, bg=BG, fg=MUTED, font=font(10), anchor='w',
                     justify='left', wraplength=max(280, self.winfo_width() - 90)).pack(anchor='w', pady=(4, 0))
        return holder

    def section(self, parent, title):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill='x', pady=(10, 6))
        tk.Label(row, text=title.upper(), bg=BG, fg=DIM, font=font(8, 'bold'), anchor='w').pack(anchor='w')
        return row

    def field(self, parent, label, variable, hint='', show=None, width=None):
        holder = tk.Frame(parent, bg=SURFACE)
        holder.pack(fill='x', pady=(0, 10))
        tk.Label(holder, text=label, bg=SURFACE, fg=MUTED, font=font(9), anchor='w').pack(anchor='w')
        entry = ttk.Entry(holder, textvariable=variable, show=show or '', width=width or 24)
        entry.pack(fill='x', pady=(4, 0))
        if hint:
            tk.Label(holder, text=hint, bg=SURFACE, fg=DIM, font=font(8), anchor='w',
                     justify='left', wraplength=max(240, self.winfo_width() - 120)).pack(anchor='w', pady=(3, 0))
        return entry

    # ----------------------------------------------------------------- home
    def build_home(self, parent):
        holder = tk.Frame(parent, bg=BG)
        holder.pack(fill='both', expand=True)
        column = tk.Frame(holder, bg=BG)
        column.place(relx=0.5, rely=0.04, anchor='n')
        self.power = PowerButton(column, command=self.toggle_proxy,
                                 size=176 if self.layout_mode == 'compact' else 216)
        self.power.pack()
        self.home_caption = tk.Label(column, textvariable=self.status, bg=BG, fg=MUTED,
                                     font=font(11), justify='center',
                                     wraplength=max(240, self.winfo_width() - 120))
        self.home_caption.pack(pady=(18, 0))
        self.home_line = tk.Label(column, text='', bg=BG, fg=ACCENT2, font=font(10, 'bold'))
        self.home_line.pack(pady=(8, 0))
        hint = tk.Label(column, text='Как подключить браузер по DPI →', bg=BG, fg=ACCENT2,
                        font=font(9, 'bold'), cursor='hand2')
        hint.pack(pady=(14, 0))
        hint.bind('<Button-1>', lambda e: self.show_page('help'))
        hint.bind('<Enter>', lambda e: hint.configure(fg=ACCENT))
        hint.bind('<Leave>', lambda e: hint.configure(fg=ACCENT2))
        self.refresh_home()

    def refresh_home(self):
        if self.page_key != 'home' or self.current_page is None:
            return
        online, busy = self.ready, self.pending_proxy is not None
        try:
            self.power.set_state('on' if online else ('connecting' if busy else 'off'))
            self.home_caption.config(fg=OK if online else (ACCENT2 if busy else MUTED),
                                     text=(self.status_hint.get() if online else
                                           ('Подключаемся — проверяем сервер.' if busy else
                                            'Выберите сервер в капсуле сверху и нажмите кнопку.')))
            if online:
                self.home_line.config(text=f"{self.address.get()}   ·   {self.uptime_text()}"
                                            f"   ·   {Island._format_speed(self.speed_value)}")
            else:
                server = self.selected_server(self.server_choice)
                self.home_line.config(text=f'Сервер: {server.label()}' if server else 'Сервер не выбран')
        except (tk.TclError, AttributeError):
            pass

    # -------------------------------------------------------------- servers
    def build_servers(self, parent):
        # The catalogue itself is reachable from the island on every page; this
        # page is the full-screen list for long browsing and for own servers.
        self.heading(parent, 'Серверы', 'Наш список стран. Свой VPS добавляется кнопкой ниже.')
        card = Card(parent)
        card.pack(fill='x', pady=(0, 12))
        body = card.body
        current = self.selected_server(self.server_choice)
        head = tk.Frame(body, bg=SURFACE)
        head.pack(fill='x')
        tk.Label(head, text='Выбран', bg=SURFACE, fg=DIM, font=font(8, 'bold')).pack(anchor='w')
        tk.Label(head, text=current.label() if current else 'Сервер не выбран', bg=SURFACE,
                 fg=TEXT, font=font(13, 'bold')).pack(anchor='w')
        tk.Label(head, text=f'{current.host}:{current.port}' if current else 'Каталог загрузится сам при запуске.',
                 bg=SURFACE, fg=MUTED, font=font(8)).pack(anchor='w', pady=(2, 0))
        buttons = tk.Frame(body, bg=SURFACE)
        buttons.pack(fill='x', pady=(12, 0))
        RoundButton(buttons, 'Выбрать свой сервер', self.add_server_dialog, height=40).pack(side='left')
        RoundButton(buttons, 'Обновить каталог', self.refresh_catalog, kind='ghost',
                    height=40).pack(side='left', padx=8)
        if current:
            RoundButton(buttons, 'Проверить', self.test_server, kind='ghost',
                        height=40).pack(side='left')

        card = Card(parent)
        card.pack(fill='x', pady=(0, 12))
        body = card.body
        head = tk.Frame(body, bg=SURFACE)
        head.pack(fill='x')
        tk.Label(head, text='Наши серверы', bg=SURFACE, fg=TEXT, font=font(12, 'bold')).pack(side='left')
        tk.Label(head, textvariable=self.catalog_status, bg=SURFACE, fg=MUTED,
                 font=font(8)).pack(side='right')
        search = tk.Frame(body, bg=SURFACE)
        search.pack(fill='x', pady=(8, 8))
        ttk.Entry(search, textvariable=self.search_text).pack(side='left', fill='x', expand=True)
        self.search_text.trace_add('write', lambda *a: self.fill_server_list(
            getattr(self, 'server_list_box', None)))
        self.server_list_box = tk.Frame(body, bg=SURFACE)
        self.server_list_box.pack(fill='x')
        self.fill_server_list(self.server_list_box)
        tk.Label(body, text='Список стран приходит из Supabase. Бесплатные тестовые релеи могут '
                            'пропадать — тогда «Обновить каталог».',
                 bg=SURFACE, fg=DIM, font=font(8), anchor='w', justify='left',
                 wraplength=max(240, self.winfo_width() - 120)).pack(anchor='w', pady=(8, 0))

    def fill_server_list(self, holder):
        if holder is None or not holder.winfo_exists():
            return
        for child in holder.winfo_children():
            child.destroy()
        query = (self.search_text.get() or '').strip().lower()
        active = self.selected_server(self.server_choice)
        active_key = active.key if active else ''
        shown = 0
        for server in self.server_list:
            haystack = ' '.join((server.name, server.country, server.city, server.host)).lower()
            if query and query not in haystack:
                continue
            row = ListRow(holder, server.label(), f'{server.host}:{server.port}',
                          badge=(server.country or '•')[:3], selected=server.key == active_key,
                          command=lambda s=server: self.choose_server(s))
            row.pack(fill='x', pady=3)
            shown += 1
            if shown >= 60:
                break
        if not shown:
            tk.Label(holder, text='Список пуст — нажмите «Обновить каталог».',
                     bg=SURFACE, fg=MUTED, font=font(9), anchor='w').pack(anchor='w', pady=8)

    def choose_server(self, server):
        self.server_choice.set(server.key)
        self.settings_changed()
        if getattr(self, 'island', None) is not None:
            self.island.set_state(**self.island_state())
            self.island.set_servers(self.server_list)
        self.refresh_home()
        if self.page_key == 'servers' and self.current_page is not None:
            self.show_page('servers', force=True)
        self.toast_tone(f'Сервер: {server.label()}' + ('  ·  переподключитесь' if self.ready else ''), 'info')

    def set_chain(self, server):
        self.chain_choice.set(server.key)
        self.settings_changed()
        self.toast_tone(f'Промежуточный сервер: {server.label()}', 'info')

    def test_server(self):
        server = self.selected_server(self.server_choice)
        if not server:
            self.toast_tone('Сначала выберите сервер.', 'warn')
            return
        self.toast_tone(f'Проверяем {server.host}:{server.port}…', 'info')

        def work():
            import socket
            started = time.monotonic()
            try:
                with socket.create_connection((server.host, server.port), timeout=6):
                    elapsed = (time.monotonic() - started) * 1000
                self.results.put(('toast', (f'Сервер отвечает · {elapsed:.0f} мс', 'ok')))
            except OSError as exc:
                self.results.put(('toast', (f'Сервер недоступен: {exc}', 'warn')))
        threading.Thread(target=work, daemon=True).start()

    def close_server_picker(self):
        self.island_clear()

    # -------------------------------------------------------------- settings
    def build_settings(self, parent):
        self.heading(parent, 'Настройки', 'Только главное. Остальное — в расширенных параметрах.')
        card = Card(parent)
        card.pack(fill='x', pady=(0, 12))
        body = card.body
        tk.Label(body, text='Режим', bg=SURFACE, fg=TEXT, font=font(12, 'bold')).pack(anchor='w')
        Segmented(body, self.mode, SIMPLE_PROFILES, command=self.on_mode, height=40).pack(fill='x', pady=(8, 4))
        self.preset_note = tk.Label(body, text=PROFILE_DESCRIPTIONS.get(self.preset.get(), ''),
                                    bg=SURFACE, fg=MUTED, font=font(9), anchor='w', justify='left',
                                    wraplength=max(240, self.winfo_width() - 120))
        self.preset_note.pack(anchor='w', pady=(2, 10))
        self.port_entry = self.field(body, 'Адрес для браузера', self.port,
                                     'Обычно 127.0.0.1:1080. Менять нужно только если порт занят.')
        switch_row = tk.Frame(body, bg=SURFACE)
        switch_row.pack(fill='x', pady=(4, 2))
        texts = tk.Frame(switch_row, bg=SURFACE)
        texts.pack(side='left', fill='x', expand=True)
        tk.Label(texts, text='Обход белых списков', bg=SURFACE, fg=TEXT, font=font(11, 'bold')).pack(anchor='w')
        tk.Label(texts, text='Разрешённые сайты — напрямую, остальные — через сервер.',
                 bg=SURFACE, fg=MUTED, font=font(9), anchor='w', justify='left',
                 wraplength=max(200, self.winfo_width() - 220)).pack(anchor='w')
        Switch(switch_row, self.whitelist_enabled, command=lambda: (self.settings_changed(),
                                                                   self.refresh_extras())).pack(side='right')

        self.extras_button = RoundButton(parent, 'Расширенные параметры', self.toggle_extras, kind='ghost',
                                         height=44)
        self.extras_button.pack(fill='x', pady=(0, 10))
        self.extras = tk.Frame(parent, bg=BG)
        self.save_button = RoundButton(parent, 'Сохранить', self.save_clicked, height=46)
        self.save_button.pack(fill='x', pady=(4, 6))
        self.settings_note = tk.Label(parent, textvariable=self.update_status, bg=BG, fg=DIM,
                                      font=font(8), anchor='w', justify='left',
                                      wraplength=max(240, self.winfo_width() - 80))
        self.settings_note.pack(anchor='w')
        self.build_extras(self.extras)

    def refresh_extras(self):
        if not getattr(self, 'extras_open', False) or not self.extras.winfo_exists():
            return
        for child in self.extras.winfo_children():
            child.destroy()
        self.build_extras(self.extras)

    def toggle_extras(self):
        self.extras_open = not getattr(self, 'extras_open', False)
        if self.extras_open:
            self.extras.pack(fill='x', before=self.save_button, pady=(0, 10))
            self.refresh_extras()
            self.extras_button.set_text('Скрыть расширенные параметры')
        else:
            self.extras.pack_forget()
            self.extras_button.set_text('Расширенные параметры')

    def build_extras(self, holder):
        card = Card(holder)
        card.pack(fill='x', pady=(0, 12))
        body = card.body
        tk.Label(body, text='Список напрямую и блокировка', bg=SURFACE, fg=TEXT,
                 font=font(12, 'bold')).pack(anchor='w')
        self.whitelist_entry = self.field(body, 'Белый список', self.whitelist_hosts,
                                          'example.ru, *.gosuslugi.ru, 10.0.0.0/8')
        self.blocked_entry = self.field(body, 'Блокировать', self.blocked_hosts, 'ads.example')
        self.whitelist_entry.bind('<KeyRelease>', self.settings_changed)
        self.blocked_entry.bind('<KeyRelease>', self.settings_changed)

        card = Card(holder)
        card.pack(fill='x', pady=(0, 12))
        body = card.body
        tk.Label(body, text='Серверы и цепочка', bg=SURFACE, fg=TEXT, font=font(12, 'bold')).pack(anchor='w')
        tk.Label(body, text='Необязательный промежуточный сервер: вы → A → B → сайт.',
                 bg=SURFACE, fg=MUTED, font=font(9), anchor='w', justify='left',
                 wraplength=max(240, self.winfo_width() - 120)).pack(anchor='w', pady=(2, 8))
        self.chain_box = ttk.Combobox(body, textvariable=self.chain_choice,
                                      values=[''] + [s.key for s in self.server_list], state='readonly')
        self.chain_box.pack(fill='x')
        self.catalog_entry = self.field(body, 'Каталог серверов (HTTPS)', self.catalog_url,
                                        'https://<проект>.supabase.co/rest/v1/tw1gss_servers?select=*')
        self.catalog_entry.bind('<KeyRelease>', self.settings_changed)
        self.refresh_button = RoundButton(body, 'Обновить каталог', self.refresh_catalog, kind='ghost', height=38)
        self.refresh_button.pack(anchor='w', pady=(4, 0))

        card = Card(holder)
        card.pack(fill='x', pady=(0, 12))
        body = card.body
        tk.Label(body, text='Интерфейс', bg=SURFACE, fg=TEXT, font=font(12, 'bold')).pack(anchor='w')
        language_row = tk.Frame(body, bg=SURFACE)
        language_row.pack(fill='x', pady=(8, 0))
        tk.Label(language_row, text='Язык', bg=SURFACE, fg=MUTED, font=font(9)).pack(side='left')
        box = ttk.Combobox(language_row, textvariable=self.language_choice, values=list(i18n.LANGUAGES),
                           state='readonly', width=16)
        box.pack(side='right')
        box.bind('<<ComboboxSelected>>', self.settings_changed)
        self.preset_box = ttk.Combobox(body, textvariable=self.preset, values=list(PROFILES), state='readonly')
        self.preset_box.pack(fill='x', pady=(10, 0))
        self.server_box = ttk.Combobox(body, textvariable=self.server_choice, values=list(self.server_map),
                                       state='readonly')
        self.server_box.pack(fill='x', pady=(8, 0))
        self.add_catalog_button = RoundButton(body, 'Твигс и оформление', self.open_preferences, kind='ghost', height=38)
        self.add_catalog_button.pack(anchor='w', pady=(10, 0))

    def on_mode(self, value):
        self.preset.set(dict(SIMPLE_PROFILES).get(value, 'TCP + TLS'))
        if getattr(self, 'preset_note', None) is not None:
            try:
                self.preset_note.config(text=PROFILE_DESCRIPTIONS.get(self.preset.get(), ''))
            except tk.TclError:
                pass
        self.settings_changed()

    # ------------------------------------------------------------------ help
    def build_help(self, parent):
        self.heading(parent, 'Подключение по DPI', 'Прокси не меняет системные настройки сам — это шаг за шагом.')
        steps = [
            ('1', 'Запустите подключение', 'На главной нажмите круглую кнопку — она станет «Подключено», '
                                           'а адрес появится ниже.'),
            ('2', 'Откройте настройки браузера', 'Firefox: Настройки → Основные → Настройки сети → Настроить.'),
            ('3', 'Укажите SOCKS5', f'Хост 127.0.0.1, порт {self.port.get() or "1080"}, выберите SOCKS v5 '
                                   'и включите «DNS через SOCKS v5».'),
            ('4', 'Проверьте сайт', 'Кнопка «Проверить сайт» покажет HTTPS-ответ и проверенный сертификат.'),
        ]
        card = Card(parent)
        card.pack(fill='x', pady=(0, 12))
        body = card.body
        for number, title, text in steps:
            row = tk.Frame(body, bg=SURFACE)
            row.pack(fill='x', pady=6)
            badge = tk.Canvas(row, width=34, height=34, bg=SURFACE, highlightthickness=0)
            badge.pack(side='left', anchor='n')
            badge.create_oval(1, 1, 33, 33, fill=mix(SURFACE, ACCENT_DEEP, .5), outline=BORDER_SOFT)
            badge.create_text(17, 17, text=number, fill=ACCENT2, font=font(10, 'bold'))
            texts = tk.Frame(row, bg=SURFACE)
            texts.pack(side='left', fill='x', expand=True, padx=(10, 0))
            tk.Label(texts, text=title, bg=SURFACE, fg=TEXT, font=font(11, 'bold'), anchor='w').pack(anchor='w')
            tk.Label(texts, text=text, bg=SURFACE, fg=MUTED, font=font(9), anchor='w', justify='left',
                     wraplength=max(220, self.winfo_width() - 200)).pack(anchor='w')
        copy_row = tk.Frame(body, bg=SURFACE)
        copy_row.pack(fill='x', pady=(10, 0))
        tk.Label(copy_row, textvariable=self.address, bg=SURFACE, fg=ACCENT2,
                 font=font(11, 'bold')).pack(side='left')
        self.copy_help_button = RoundButton(copy_row, 'Копировать', self.copy_address, kind='ghost', height=36)
        self.copy_help_button.pack(side='right')

        card = Card(parent)
        card.pack(fill='x', pady=(0, 12))
        body = card.body
        tk.Label(body, text='Отдельное окно Brave', bg=SURFACE, fg=TEXT, font=font(12, 'bold')).pack(anchor='w')
        tk.Label(body, text='Команда открывает отдельный профиль с прокси, не трогая закладки.',
                 bg=SURFACE, fg=MUTED, font=font(9), anchor='w', justify='left',
                 wraplength=max(240, self.winfo_width() - 120)).pack(anchor='w', pady=(2, 8))
        self.brave_button = RoundButton(body, 'Скопировать команду', self.copy_brave, kind='ghost', height=38)
        self.brave_button.pack(anchor='w')

        card = Card(parent)
        card.pack(fill='x')
        body = card.body
        tk.Label(body, text='Что важно знать', bg=SURFACE, fg=TEXT, font=font(12, 'bold')).pack(anchor='w')
        for line in ('Стратегии DPI работают для TCP; UDP и QUIC приложение браузера может обходить прокси.',
                     'Прокси доступен только локально и без пароля.',
                     'Это не средство анонимности: IP скрывает только выбранный сервер.'):
            tk.Label(body, text='•  ' + line, bg=SURFACE, fg=MUTED, font=font(9), anchor='w',
                     justify='left', wraplength=max(240, self.winfo_width() - 120)).pack(anchor='w', pady=2)
        self.refresh_help()

    def refresh_help(self):
        if getattr(self, 'copy_help_button', None) is not None:
            try:
                state = 'normal' if self.ready else 'disabled'
                self.copy_help_button.configure(state=state)
                self.brave_button.configure(state='normal' if self.ready and sys.platform == 'win32' else 'disabled')
            except tk.TclError:
                pass

    # --------------------------------------------------------------- helpers
    def toast_tone(self, message, tone='info'):
        if getattr(self, 'toast', None) is not None:
            self.toast.show(message, tone)
            self.toast.pack(fill='x', padx=10, pady=(2, 0), before=self.content)
            self.after(6000, self.clear_toast)

    def clear_toast(self):
        if getattr(self, 'toast', None) is not None and self.toast.message:
            self.toast.pack_forget()

    def server_labels(self):
        labels = ['Не выбран']
        self.server_map = {'Не выбран': ''}
        for server in self.server_list:
            label = server.label()
            if label in self.server_map:
                label = f'{label} ({server.key})'
            self.server_map[label] = server.key
            labels.append(label)
        return labels

    def selected_server(self, variable):
        value = str(variable.get() or '')
        if not value:
            return None
        return server_catalog.find(self.server_list, value)

    def uptime_text(self):
        if not self.ready or not self.connected_at:
            return '—'
        seconds = int(time.monotonic() - self.connected_at)
        return f'{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}'

    def speed_tick(self):
        """Measure live throughput through the route every second while online."""
        if self.ready and self.proxy is not None:
            counters = getattr(self.proxy, 'bytes_sent', 0), getattr(self.proxy, 'bytes_received', 0)
            previous = getattr(self, '_last_counters', None)
            self._last_counters = counters
            if previous is not None:
                delta = max(0, (counters[0] + counters[1]) - (previous[0] + previous[1]))
                self.speed_value = delta / 1024.0
                self.speed_peak = max(self.speed_peak, self.speed_value)
                self.island.push_speed(self.speed_value)
        else:
            self._last_counters = None
            if self.speed_value:
                self.speed_value = 0.0
        self.island.set_state(uptime=self.uptime_text(), speed=self.island._format_speed(self.speed_value))
        self.island.tick()
        if getattr(self, 'power', None) is not None:
            try:
                self.power.tick()
            except tk.TclError:
                pass
        try:
            self.refresh_home()
        except tk.TclError:
            pass
        self.after(1000, self.speed_tick)

    speed_tick_alive = True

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
            self.toast_tone('Адрес скопирован', 'ok')

    def copy_brave(self):
        if self.ready and self.copy_text(brave_command(self.active_port)):
            self.toast_tone('Команда для Brave скопирована', 'ok')
        elif not self.ready:
            self.toast_tone('Сначала подключитесь', 'warn')

    # ---------------------------------------------------------------- proxy
    def toggle_proxy(self):
        if self.pending_proxy is not None:
            return
        if self.proxy is not None:
            self.stop_proxy()
        else:
            self.start_proxy()

    def profile_text(self, preset):
        server = self.selected_server(self.server_choice)
        if server is None:
            return f'{preset} · напрямую'
        country = server.country or server.city or server.name
        return f'{preset} · через {country}'

    def build_policy_and_chain(self, values):
        """Turn the UI into a routing policy plus the relay chain.

        Selecting a server means "send traffic through it". Hosts in the
        allowlist always stay direct, which is exactly what the whitelist
        bypass mode needs; with an empty allowlist every destination is
        relayed, so a plain "connect to my VPS" works without extra switches.
        """
        upstreams = []
        for variable in (self.server_choice, self.chain_choice):
            server = self.selected_server(variable)
            if server is None:
                continue
            secrets = self.server_secrets.get(server.key)
            if secrets:
                server = server_catalog.Server({**server.to_dict(), 'username': secrets[0],
                                                'password': secrets[1]})
            if server.key in {s.key for s in upstreams}:
                continue
            upstreams.append(server)
        policy = WhitelistPolicy.from_settings(values)
        if upstreams:
            policy = WhitelistPolicy(policy.whitelist, policy.blocked, default=RELAY)
        elif policy.default == RELAY:
            raise ValueError('Включён обход белых списков, но сервер не выбран.')
        return policy, [server.to_upstream() for server in upstreams]

    def start_proxy(self):
        if self.proxy is not None or self.pending_proxy is not None:
            return
        values = self.settings_values()
        try:
            port = parse_port(values['port'])
            if values['preset'] not in PROFILES:
                raise ValueError('Выберите стратегию.')
            policy, chain = self.build_policy_and_chain(values)
            save_settings(values)
            self.saved_settings = values
            proxy = ProxyServer(port, values['preset'], policy=policy, chain=chain)
        except (ValueError, OSError, TimeoutError, RuntimeError, RuleError) as exc:
            self.play_sound('error')
            self.toast_tone(start_error_message(exc, values['port']), 'warn')
            messagebox.showerror('Не удалось подключиться', start_error_message(exc, values['port']), parent=self)
            return
        self.pending_proxy = proxy
        self.status.set('Подключаемся…')
        self.status_hint.set('Запускаем локальный прокси и проверяем сервер.')
        self.island.set_state(**self.island_state())
        self.refresh_home()

        def work():
            error = None
            try:
                proxy.start()
            except Exception as exc:  # surfaced through the queue, never swallowed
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
        if error is not None:
            self.status.set('Не подключено')
            self.status_hint.set('Проверьте порт и сервер, затем попробуйте снова.')
            self.island.set_state(**self.island_state())
            self.play_sound('error')
            self.react_pet('proxy_error')
            self.refresh_home()
            messagebox.showerror('Не удалось подключиться', start_error_message(error, port), parent=self)
            return
        self.proxy = proxy
        self.active_port = port
        self.active_preset = values['preset']
        self.connected_at = time.monotonic()
        self.generation += 1
        self.ready = True
        self.address.set(f'{HOST}:{port}')
        self.profile_display.set(self.profile_text(values['preset']))
        self.island.set_state(**self.island_state())
        self.status.set('Подключено')
        self.status_hint.set('Адрес для браузера готов — можно открывать сайты.')
        self.play_sound('on')
        self.react_pet('proxy_on')
        self.refresh_home()
        self.refresh_help()
        self.toast_tone(f'Подключено · {HOST}:{port}', 'ok')

    def stop_proxy(self):
        proxy, self.proxy = self.proxy, None
        self.ready = False
        self.active_port = None
        self.active_preset = None
        self.connected_at = None
        self.generation += 1
        self.speed_value = 0.0
        self._last_counters = None
        if proxy:
            proxy.stop()
            self.play_sound('off')
            self.react_pet('proxy_off')
        self.address.set('Нет активного адреса')
        self.profile_display.set('Не запущен')
        self.status.set('Не подключено')
        self.status_hint.set('Нажмите круглую кнопку, чтобы подключиться.')
        self.island.set_state(**self.island_state())
        self.refresh_home()
        self.refresh_help()
        self.toast_tone('Отключено', 'info')

    # ------------------------------------------------------------ settings io
    def settings_values(self):
        return {'port': self.port.get().strip(), 'preset': self.preset.get(), 'url': self.url.get().strip(),
                'language': i18n.LANGUAGES.get(self.language_choice.get(), 'ru'),
                'whitelist_enabled': bool(self.whitelist_enabled.get()),
                'whitelist_hosts': self.whitelist_hosts.get().strip(),
                'blocked_hosts': self.blocked_hosts.get().strip(),
                'catalog_url': self.catalog_url.get().strip(),
                'server': str(self.server_choice.get() or ''),
                'chain': str(self.chain_choice.get() or '')}

    def settings_changed(self, *args):
        if getattr(self, 'preset_note', None) is not None:
            try:
                self.preset_note.config(text=PROFILE_DESCRIPTIONS.get(self.preset.get(), ''))
            except tk.TclError:
                pass
        try:
            current = self.settings_values()
        except tk.TclError:
            return
        changed = any(current[key] != self.saved_settings.get(key) for key in current)
        if getattr(self, 'update_status', None) is not None:
            self.update_status.set('Есть несохранённые изменения.' if changed else 'Всё сохранено.')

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
        self.toast_tone('Настройки сохранены', 'ok')
        self.paint_utility()
        return True

    def lock_settings(self, locked):
        return  # the new interface keeps inputs editable; the proxy locks its own port

    # ------------------------------------------------------------- catalog
    def check_updates(self):
        def work():
            try:
                release = updater.check_for_update(updater.current_version())
                message = ('У вас последняя версия.' if release is None else
                           f'Доступна версия {release["version"]} — скачайте её на странице выпуска.')
            except updater.UpdateError:
                message = 'Проверить обновления не удалось (нет доступа к GitHub).'
            self.results.put(('update', (release, message)))
        threading.Thread(target=work, daemon=True).start()

    def finish_update_check(self, release, message):
        self.update_status.set(message)

    def refresh_catalog(self):
        if self.catalog_busy:
            return
        url = self.catalog_url.get().strip()
        self.catalog_status.set('Обновляем каталог…')
        self.catalog_busy = True

        def work():
            try:
                if url:
                    found = server_catalog.fetch(url)
                    merged = {s.key: s for s in self.server_list}
                    merged.update({s.key: s for s in found})
                    server_catalog.save_local(list(merged.values()))
                    result = (list(merged.values()), f'{len(found)} серверов из каталога · всего {len(merged)}')
                else:
                    result = (server_catalog.load_local(), 'Адрес каталога не задан')
            except (OSError, ValueError, RuleError) as exc:
                result = (None, 'Не удалось обновить: ' + str(exc))
            self.results.put(('catalog', result))
        threading.Thread(target=work, daemon=True).start()

    def finish_catalog(self, servers, message):
        self.catalog_busy = False
        if servers is not None and not self.saved_settings.get('catalog_seen'):
            # Remember that the built-in test catalogue has been fetched once, so
            # a cleared field stays cleared.
            self.saved_settings['catalog_seen'] = True
            try:
                save_settings({**self.settings_values(), 'catalog_seen': True,
                               'catalog_url': self.catalog_url.get().strip()})
            except (ValueError, OSError):
                pass
        if servers is not None:
            self.server_list = servers
            self.server_labels()
            if self.page_key == 'servers' and self.current_page is not None:
                self.show_page('servers', force=True)
        self.catalog_status.set(message)
        self.toast_tone(message, 'ok' if servers is not None else 'warn')

    def add_server_dialog(self):
        dialog = tk.Toplevel(self)
        dialog.title('Свой сервер')
        dialog.configure(bg=BG)
        dialog.geometry('420x470')
        dialog.transient(self)
        shell = Card(dialog, bg=BG)
        shell.pack(fill='both', expand=True, padx=14, pady=14)
        body = shell.body
        tk.Label(body, text='Добавить сервер', bg=SURFACE, fg=TEXT, font=font(15, 'bold')).pack(anchor='w')
        tk.Label(body, text='Пароль хранится только в памяти сессии.', bg=SURFACE, fg=DIM,
                 font=font(8)).pack(anchor='w', pady=(2, 8))
        fields = {}
        for key, title, hint, secret in (('name', 'Название', 'Мой VPS', False),
                                         ('country', 'Страна', 'DE', False),
                                         ('city', 'Город', 'Frankfurt', False),
                                         ('host', 'Адрес или IP', '', False),
                                         ('port', 'Порт SOCKS5', '1080', False),
                                         ('username', 'Логин', '', False),
                                         ('password', 'Пароль', '', True)):
            variable = tk.StringVar(value=hint)
            entry = self.field(body, title, variable, show='•' if secret else None)
            fields[key] = variable
        def save():
            try:
                server = server_catalog.Server({key: variable.get() for key, variable in fields.items()})
                server.to_upstream()
            except (ValueError, RuleError) as exc:
                messagebox.showerror('Проверьте данные', str(exc), parent=dialog)
                return
            self.server_list = [s for s in self.server_list if s.key != server.key] + [server]
            try:
                server_catalog.save_local([s.to_dict() for s in self.server_list])
            except OSError as exc:
                messagebox.showerror('Не удалось сохранить каталог', str(exc), parent=dialog)
                return
            self.server_secrets[server.key] = (server.username, server.password)
            self.server_labels()
            self.server_choice.set(server.key)
            self.settings_changed()
            if getattr(self, 'island', None) is not None:
                self.island.set_state(**self.island_state())
                self.island.set_servers(self.server_list)
            if self.page_key == 'servers' and self.current_page is not None:
                self.show_page('servers', force=True)
            self.toast_tone(f'Добавлен {server.label()}', 'ok')
            dialog.destroy()
        RoundButton(body, 'Сохранить сервер', save, height=44).pack(fill='x', pady=(8, 0))

    # ------------------------------------------------------------- polling
    def poll(self):
        try:
            while True:
                item = self.results.get_nowait()
                kind = item[0]
                if kind == 'catalog':
                    self.finish_catalog(*item[1])
                    continue
                if kind == 'update':
                    self.finish_update_check(*item[1])
                    continue
                if kind == 'toast':
                    self.toast_tone(*item[1])
                    continue
                generation, success, result = item
                self.checking = False
                if generation == self.generation:
                    self.result.set(result)
                    self.react_pet('reply' if success else 'proxy_error')
                    if not success:
                        self.play_sound('error')
        except queue.Empty:
            pass
        try:
            while True:
                self.finish_start(*self.start_results.get_nowait())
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
        if self.proxy and not self.proxy.is_alive():
            error = self.proxy.error
            self.stop_proxy()
            self.status.set('Соединение прервано')
            self.status_hint.set(f'Ошибка ядра: {error}' if error else 'Ядро неожиданно остановилось.')
            self.toast_tone('Соединение прервано. Проверьте сервер.', 'warn')
        self.after(200, self.poll)

    def check(self):
        if not self.ready or self.checking:
            self.toast_tone('Сначала подключитесь.', 'warn')
            return
        self.checking = True
        self.result.set('Проверяем через маршрут…')
        url, generation, port = self.url.get(), self.generation, self.active_port

        def run():
            try:
                status, reason = check_https(url, proxy_port=port)
                text = f'Ответ {status} {reason}. Откройте сайт в браузере, чтобы убедиться.'
                ok = True
            except (OSError, ValueError, UnicodeError, http.client.HTTPException) as exc:
                text, ok = check_error_message(exc), False
            self.results.put((generation, ok, text))
        threading.Thread(target=run, daemon=True).start()

    # ---------------------------------------------------------- appearance
    def set_theme(self, theme, key=None, color=None, persist=True):
        """Recolour the running interface for the two built-in looks.

        The violet palette is the product default; the monochrome one exists for
        users who need less colour. Custom colours from the pet panel apply to
        the four canvas colours and are re-applied to every widget.
        """
        palettes = {
            'Фиолетовая': {'background': '#10002b', 'surface': '#240046', 'text': '#f5edff',
                           'accent': '#c77dff'},
            'Монохромная': {'background': '#161616', 'surface': '#242424', 'text': '#f2f2f2',
                            'accent': '#cfcfcf'},
        }
        new = dict(self.twigs['colors'] if theme == 'Своя'
                   else palettes.get(theme, palettes['Фиолетовая']))
        if key and color:
            new[key] = color
        old = self.theme_colors
        replacements = {old['background'].lower(): new['background'], old['surface'].lower(): new['surface'],
                        old['text'].lower(): new['text'], old['accent'].lower(): new['accent']}

        def recolor(widget):
            for field in ('background', 'foreground', 'activebackground', 'activeforeground',
                          'highlightbackground', 'highlightcolor', 'insertbackground', 'bg', 'fg'):
                try:
                    current = widget.cget(field)
                    if isinstance(current, str) and current.lower() in replacements:
                        widget.configure(**{field: replacements[current.lower()]})
                except tk.TclError:
                    pass
            for child in widget.winfo_children():
                if not isinstance(child, tk.Toplevel):
                    recolor(child)
        recolor(self)
        self.theme_colors = new
        self.twigs['theme'] = theme
        self.twigs['colors'] = new
        self.paint_brand()
        self.paint_utility()
        if self.current_page is not None:
            self.show_page(self.page_key, force=True)
        self.island.render()
        if persist:
            self.persist_twigs()

    # ------------------------------------------------------- preferences hook
    def open_twigs(self):
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.lift()
        else:
            self.twigs_window = TwigsPanel(self)

    def open_preferences(self):
        self.open_twigs()
        try:
            self.twigs_window.tabs.select(self.twigs_window.prefs_tab)
        except (tk.TclError, AttributeError):
            pass

    # ------------------------------------------------------------- life cycle
    def show_terms(self):
        if self.twigs['terms_seen']:
            return
        window = tk.Toplevel(self)
        window.title('Информация и правила Tw1gss')
        window.configure(bg=BG)
        window.geometry('640x520')
        window.transient(self)
        window.grab_set()
        shell = Card(window, bg=BG)
        shell.pack(fill='both', expand=True, padx=14, pady=14)
        body = shell.body
        tk.Label(body, text='Добро пожаловать в Tw1gss', bg=SURFACE, fg=TEXT, font=font(17, 'bold')).pack(anchor='w')
        text = tk.Text(body, wrap='word', height=13, bg=SURFACE_ALT, fg=MUTED, bd=0, relief='flat',
                       font=font(10), padx=12, pady=10, insertbackground=ACCENT)
        text.pack(fill='both', expand=True, pady=10)

        def display(value):
            text.config(state='normal')
            text.delete('1.0', 'end')
            text.insert('1.0', value)
            text.config(state='disabled')
        display(privacy_text.SUMMARY)
        row = tk.Frame(body, bg=SURFACE)
        row.pack(fill='x')

        def finish():
            if self.twigs['observe']:
                self.twigs['observe'] = False
                self.observation_changed()
            self.twigs['terms_seen'] = True
            self.persist_twigs()
            window.destroy()
        RoundButton(row, 'Полные правила', lambda: display(privacy_text.DETAILS), kind='ghost',
                    height=40).pack(side='left')
        RoundButton(row, 'Продолжить', finish, height=40).pack(side='right')
        window.protocol('WM_DELETE_WINDOW', finish)

    def show_splash(self):
        splash = tk.Toplevel(self)
        splash.title('Tw1gss')
        splash.configure(bg=BG)
        splash.geometry('360x330')
        splash.resizable(False, False)
        canvas = tk.Canvas(splash, width=360, height=280, bg=BG, highlightthickness=0)
        canvas.pack()
        canvas.create_oval(110, 40, 250, 180, fill=mix(BG, ACCENT_DEEP, .45), outline=BORDER_SOFT)
        canvas.create_image(180, 110, image=self.pet_image)
        canvas.create_text(180, 210, text='TW1GSS', fill=TEXT, font=font(24, 'bold'))
        canvas.create_text(180, 240, text='VPN · DPI · Твигс', fill=ACCENT2, font=font(9, 'bold'))
        self.play_sound('startup')
        done = [False]

        def finish():
            if done[0]:
                return
            done[0] = True
            splash.destroy()
            self.after(150, self.show_terms)
        RoundButton(splash, 'Продолжить', finish, kind='ghost', height=38).pack(pady=6)
        splash.protocol('WM_DELETE_WINDOW', finish)
        if not self.twigs['motion']:
            self.after(1400, finish)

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
