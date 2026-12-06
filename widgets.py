"""Reusable violet-themed widgets: pills, switches, the Dynamic Island, graphs.

Tk has no rounded corners and no blur, so everything here is drawn on a
``Canvas`` at device-independent sizes. That keeps the UI sharp at any
resolution (no upscaled bitmaps, no gaussian blur) and keeps the code small.
Each widget re-renders on ``<Configure>`` so layouts stay correct from a 360 px
phone window up to an ultrawide monitor.
"""
import math

try:  # Tests import the drawing helpers without a display; the app needs Tk.
    import tkinter as tk
except ImportError:  # pragma: no cover - headless test environments
    class _Stub:
        Canvas = Frame = object
        def __getattr__(self, name):
            return self
    tk = _Stub()

from theme import (ACCENT, ACCENT2, ACCENT_DEEP, BG, BORDER, BORDER_SOFT, DANGER, DIM, LIFT,
                   MUTED, OK, SURFACE, SURFACE_ALT, TEXT, font, mix, rounded_rect, shade)


class RoundButton(tk.Canvas):
    """A canvas button with a real rounded background and hover/active states."""

    def __init__(self, parent, text='', command=None, kind='primary', width=None, height=44,
                 bg=None, icon='', pad=22, **kwargs):
        self.background = bg or parent['bg']
        super().__init__(parent, height=height, bg=self.background, highlightthickness=0,
                         bd=0, cursor='hand2', **kwargs)
        self.command = command
        self.kind = kind
        self.label = text
        self.icon = icon
        self.pad = pad
        self.custom_width = width
        self.state = 'normal'
        self.hover = False
        self.bind('<Configure>', lambda e: self.render())
        self.bind('<Button-1>', self._press)
        self.bind('<ButtonRelease-1>', self._release)
        self.bind('<Enter>', self._enter)
        self.bind('<Leave>', self._leave)
        self.bind('<Return>', lambda e: self._fire())
        self.render()

    # -- public api ------------------------------------------------------
    def configure(self, cnf=None, **kwargs):  # noqa: D401 - mirrors tk API
        if 'text' in kwargs:
            self.label = kwargs.pop('text')
        if 'state' in kwargs:
            self.state = kwargs.pop('state')
        if 'command' in kwargs:
            self.command = kwargs.pop('command')
        if cnf:
            kwargs.update(cnf)
        if kwargs:
            super().configure(**kwargs)
        self.render()

    config = configure

    def set_text(self, text):
        self.label = text
        self.render()

    # -- drawing ---------------------------------------------------------
    def palette(self):
        if self.state == 'disabled':
            return mix(LIFT, BG, .55), DIM, mix(LIFT, BG, .55)
        primary = {'primary': (ACCENT, '#170029', ACCENT2),
                   'ghost': (SURFACE_ALT, ACCENT2, LIFT),
                   'danger': (mix(DANGER, BG, .35), '#ffe4ef', mix(DANGER, BG, .15)),
                   'quiet': (BG, MUTED, LIFT)}.get(self.kind, (ACCENT, '#170029', ACCENT2))
        fill, ink, hover = primary
        return (hover if self.hover else fill), ink, hover

    def render(self):
        self.delete('all')
        width = self.custom_width or self.winfo_width() or 160
        height = int(self['height'])
        fill, ink, _ = self.palette()
        rounded_rect(self, 1, 1, width - 1, height - 1, radius=height // 2,
                     fill=fill, outline='')
        text = f'{self.icon}  {self.label}'.strip() if self.icon else self.label
        self.create_text(width / 2, height / 2, text=text, fill=ink,
                         font=font(10, 'bold'), anchor='center')

    # -- events ----------------------------------------------------------
    def _enter(self, _event=None):
        self.hover = True
        self.render()

    def _leave(self, _event=None):
        self.hover = False
        self.render()

    def _press(self, _event=None):
        if self.state == 'normal':
            self._fire()

    def _release(self, _event=None):
        pass

    def _fire(self):
        if self.state == 'normal' and callable(self.command):
            self.command()


class PowerButton(tk.Canvas):
    """The one big control: a circular power button with a soft violet halo.

    The label changes with state (``Подключиться`` / ``Подключение…`` /
    ``Подключено``); the ring fills up while a connection is being established.
    Everything is vector-drawn, so it stays crisp at any scale factor.
    """

    def __init__(self, parent, command=None, size=232, bg=None, **kwargs):
        self.background = bg or parent['bg']
        super().__init__(parent, width=size, height=size, bg=self.background,
                         highlightthickness=0, bd=0, cursor='hand2', **kwargs)
        self.size = size
        self.command = command
        self.state = 'off'          # off | connecting | on
        self.hover = False
        self.phase = 0.0
        self.bind('<Configure>', lambda e: self.render())
        self.bind('<Button-1>', lambda e: self._fire())
        self.bind('<Enter>', lambda e: self._set_hover(True))
        self.bind('<Leave>', lambda e: self._set_hover(False))
        self.render()

    def _set_hover(self, value):
        if self.hover != value:
            self.hover = value
            self.render()

    def _fire(self):
        if self.state != 'connecting' and callable(self.command):
            self.command()

    def set_state(self, state):
        if state != self.state:
            self.state = state
            self.render()

    def tick(self):
        """Animate the halo; called from the app timer while online/connecting."""
        self.phase = (self.phase + 1) % 360
        if self.state in ('on', 'connecting'):
            self.render()

    def render(self):
        self.delete('all')
        width = self.winfo_width() or self.size
        height = self.winfo_height() or self.size
        cx, cy = width / 2, height / 2
        radius = min(width, height) / 2 - 10
        online = self.state == 'on'
        busy = self.state == 'connecting'
        accent = OK if online else ACCENT
        # halo: three rings of decreasing opacity, brightest when online
        rings = 3 if online else (2 if busy else 1)
        for layer in range(rings, 0, -1):
            spread = layer * 9 + (3 if self.hover else 0)
            self.create_oval(cx - radius - spread, cy - radius - spread,
                             cx + radius + spread, cy + radius + spread,
                             outline=mix(self.background, accent, 0.10 + 0.06 * layer), width=1)
        # body: a violet gradient done as concentric ovals (no images, no blur)
        steps = 14
        for step in range(steps):
            fraction = (step + 1) / steps
            shade_color = mix(shade(accent if (online or busy) else ACCENT_DEEP, -0.45),
                              self.background, 0.55 * (1 - fraction) + 0.05)
            r = radius * (1 - step / (steps * 1.15))
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=shade_color, outline='')
        if busy:
            extent = -90 - int((self.phase % 360))
            self.create_arc(cx - radius, cy - radius, cx + radius, cy + radius,
                            start=-90, extent=extent, style='arc', outline=ACCENT2, width=3)
        # ring outline
        self.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                         outline=mix(accent, TEXT, .35) if self.hover else accent, width=2)
        # power glyph
        glyph = min(46.0, radius * 0.42)
        top = cy - glyph * 0.62
        self.create_arc(cx - glyph * 0.62, cy - glyph * 0.72, cx + glyph * 0.62, cy + glyph * 0.52,
                        start=300, extent=300, style='arc', outline=TEXT, width=4)
        self.create_line(cx, top - glyph * 0.12, cx, cy - glyph * 0.02, fill=TEXT, width=4,
                         capstyle='round')
        label = {'off': 'Подключиться', 'connecting': 'Подключение…', 'on': 'Подключено'}[self.state]
        self.create_text(cx, cy + radius * 0.52, text=label, fill=TEXT, font=font(13, 'bold'))
        if online:
            self.create_text(cx, cy + radius * 0.52 + 20, text='нажмите, чтобы отключить',
                             fill=mix(TEXT, self.background, .45), font=font(7))


class Pill(tk.Canvas):
    """Small rounded label used for chips, counters and status marks."""

    def __init__(self, parent, text='', ink=None, fill=None, height=24, pad=14, bold=True, **kwargs):
        super().__init__(parent, height=height, bg=parent['bg'], highlightthickness=0, bd=0, **kwargs)
        self.label = text
        self.ink = ink or ACCENT2
        self.fill = fill or LIFT
        self.pad = pad
        self.bold = bold
        self.bind('<Configure>', lambda e: self.render())
        self.render()

    def set(self, text, ink=None, fill=None):
        self.label = text
        if ink:
            self.ink = ink
        if fill:
            self.fill = fill
        self.render()

    def render(self):
        self.delete('all')
        height = int(self['height'])
        self.configure(width=max(48, self.pad * 2 + len(self.label) * 7))
        rounded_rect(self, 1, 1, self.winfo_reqwidth() - 1, height - 1, radius=height // 2,
                     fill=self.fill, outline='')
        self.create_text(self.winfo_reqwidth() / 2, height / 2, text=self.label,
                         fill=self.ink, font=font(9, 'bold' if self.bold else 'normal'))


class Switch(tk.Canvas):
    """iOS-style switch bound to a ``tk.BooleanVar``."""

    def __init__(self, parent, variable, command=None, width=52, height=30, **kwargs):
        super().__init__(parent, width=width, height=height, bg=parent['bg'],
                         highlightthickness=0, bd=0, cursor='hand2', **kwargs)
        self.var = variable
        self.command = command
        self.w, self.h = width, height
        self.bind('<Button-1>', self.toggle)
        self.var.trace_add('write', lambda *a: self.render())
        self.render()

    def toggle(self, _event=None):
        self.var.set(not bool(self.var.get()))
        if callable(self.command):
            self.command()

    def render(self):
        self.delete('all')
        on = bool(self.var.get())
        track = ACCENT if on else mix(LIFT, '#ffffff', .06)
        rounded_rect(self, 1, 1, self.w - 1, self.h - 1, radius=self.h // 2,
                     fill=track, outline=BORDER_SOFT if not on else '')
        knob = self.h - 8
        x = self.w - knob - 4 if on else 4
        self.create_oval(x, 4, x + knob, 4 + knob, fill='#ffffff' if on else MUTED, outline='')


class Ring(tk.Canvas):
    """Circular progress/speed gauge with optional pulsing while connected."""

    def __init__(self, parent, size=92, bg=None, **kwargs):
        super().__init__(parent, width=size, height=size, bg=bg or parent['bg'],
                         highlightthickness=0, bd=0, **kwargs)
        self.size = size
        self.value = 0.0
        self.label = ''
        self.sub = ''
        self.tone = ACCENT
        self.phase = 0
        self.pulse = False
        self.render()

    def update_gauge(self, value, label, sub='', tone=None, pulse=None):
        self.value = max(0.0, min(1.0, value))
        self.label = label
        self.sub = sub
        if tone:
            self.tone = tone
        if pulse is not None:
            self.pulse = pulse
        self.render()

    def tick(self):
        if not self.pulse:
            return
        self.phase = (self.phase + 1) % 36
        self.render()

    def render(self):
        self.delete('all')
        pad = 5
        box = (pad, pad, self.size - pad, self.size - pad)
        self.create_oval(*box, outline=SURFACE_ALT, width=7)
        if self.value > 0:
            extent = -359.99 * self.value
            self.create_arc(*box, start=90, extent=extent, style='arc',
                            outline=self.tone, width=7)
        if self.pulse:
            glow = 0.25 + 0.18 * math.sin(self.phase / 36 * 2 * math.pi)
            self.create_oval(pad - 2, pad - 2, self.size - pad + 2, self.size - pad + 2,
                             outline=mix(BG, self.tone, glow), width=2)
        self.create_text(self.size / 2, self.size / 2 - (6 if self.sub else 0),
                         text=self.label, fill=TEXT, font=font(15, 'bold'))
        if self.sub:
            self.create_text(self.size / 2, self.size / 2 + 14, text=self.sub,
                             fill=MUTED, font=font(8))


class Sparkline(tk.Canvas):
    """Tiny smooth speed history; redrawn without allocation-heavy bitmaps."""

    def __init__(self, parent, height=46, bg=None, **kwargs):
        super().__init__(parent, height=height, bg=bg or parent['bg'],
                         highlightthickness=0, bd=0, **kwargs)
        self.values = []
        self.height = height
        self.bind('<Configure>', lambda e: self.render())

    def push(self, value):
        self.values = (self.values + [max(0.0, float(value))])[-48:]
        self.render()

    def render(self):
        self.delete('all')
        width = self.winfo_width() or 200
        height = self.height
        if len(self.values) < 2:
            self.create_line(6, height / 2, width - 6, height / 2, fill=SURFACE_ALT, dash=(3, 4))
            return
        peak = max(max(self.values), 1)
        step = (width - 12) / max(1, len(self.values) - 1)
        points = []
        for index, value in enumerate(self.values):
            x = 6 + index * step
            y = height - 6 - (value / peak) * (height - 14)
            points.extend((x, y))
        self.create_line(*points, fill=ACCENT, width=2, smooth=True, splinesteps=18)
        self.create_line(*points, fill=mix(BG, ACCENT2, .35), width=5, smooth=True,
                         splinesteps=18)
        self.create_oval(points[-2] - 3, points[-1] - 3, points[-2] + 3, points[-1] + 3,
                         fill=ACCENT2, outline='')


class Island(tk.Canvas):
    """The Dynamic Island: the only connection control.

    Collapsed it shows the status dot, the selected server (or ``Сервер не
    выбран``) and, while online, uptime and live speed. Clicking anywhere on the
    capsule expands it into a sheet with every catalogue server and a separate
    ``Выбрать свой сервер`` row at the bottom. The sheet paints itself on the same
    canvas and is laid over the page, so no extra windows are involved.
    """

    def __init__(self, parent, app, **kwargs):
        super().__init__(parent, height=72, bg=BG, highlightthickness=0, bd=0,
                         cursor='hand2', **kwargs)
        self.app = app
        self.state = {
            'status': 'off', 'country': '—', 'city': '', 'server': 'Сервер не выбран',
            'uptime': '—', 'speed': '0 КБ/с', 'route': 'Локально',
        }
        self.expanded = False
        self.hover = None
        self.servers = []
        self.scroll = 0
        self.phase = 0
        self.bind('<Configure>', lambda e: self.render())
        self.bind('<Button-1>', self._click)
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda e: self._set_hover(None))
        self.bind('<MouseWheel>', lambda e: self._scroll(e.delta and (-1 if e.delta > 0 else 1)))
        self.bind('<Button-4>', lambda e: self._scroll(-1))
        self.bind('<Button-5>', lambda e: self._scroll(1))

    # -- data ------------------------------------------------------------
    def set_state(self, **kwargs):
        self.state.update({k: v for k, v in kwargs.items() if v is not None})
        self.render()

    def set_servers(self, servers):
        self.servers = list(servers)
        if self.expanded:
            self.render()

    def push_speed(self, value):
        self.state['speed'] = self._format_speed(value)
        if self.state['status'] == 'on':
            self.render()

    @staticmethod
    def _format_speed(value):
        if value >= 1024:
            return f'{value / 1024:.1f} МБ/с'
        return f'{value:.0f} КБ/с'

    # -- geometry --------------------------------------------------------
    def _height(self):
        if not self.expanded:
            return 72
        rows = min(max(len(self.servers), 1), 6)
        return int(92 + rows * 44 + 96)

    def _collapsed_rect(self):
        width = self.winfo_width() or 640
        return (2, 2, width - 2, 70)

    def _row_rects(self):
        """Hit boxes of the expanded list plus the own-server and close rows."""
        width = self.winfo_width() or 640
        left, right = 14, width - 14
        rows = []
        top = 92
        for index in range(min(len(self.servers), 6)):
            rows.append((left, top + index * 44, right, top + index * 44 + 40))
        own_top = top + min(len(self.servers), 6) * 44 + 6
        own = (left, own_top, right, own_top + 46)
        return rows, own

    def _visible_slice(self):
        start = max(0, min(self.scroll, len(self.servers) - 1 if self.servers else 0))
        return start, self.servers[start:start + 6]

    # -- interaction -----------------------------------------------------
    def _set_hover(self, value):
        if self.hover != value:
            self.hover = value
            self.render()

    def _motion(self, event):
        if not self.expanded:
            self._set_hover('capsule')
            return
        rows, own = self._row_rects()
        for index, rect in enumerate(rows):
            if _inside(rect, event.x, event.y):
                self._set_hover(('row', self.scroll + index))
                return
        self._set_hover('own' if _inside(own, event.x, event.y) else 'header')

    def _scroll(self, direction):
        if not self.expanded or not self.servers:
            return
        limit = max(0, len(self.servers) - 6)
        self.scroll = max(0, min(limit, self.scroll + (direction or 0)))
        self.render()

    def _click(self, event):
        if not self.expanded:
            self.toggle_expanded(True)
            return
        if _inside((2, 2, (self.winfo_width() or 640) - 2, 80), event.x, event.y):
            self.toggle_expanded(False)
            return
        rows, own = self._row_rects()
        for index, rect in enumerate(rows):
            if _inside(rect, event.x, event.y):
                position = self.scroll + index
                if position < len(self.servers):
                    self.toggle_expanded(False)
                    self.app.choose_server(self.servers[position])
                return
        if _inside(own, event.x, event.y):
            self.toggle_expanded(False)
            self.app.add_server_dialog()

    def toggle_expanded(self, value=None):
        self.expanded = bool(value) if value is not None else not self.expanded
        self.scroll = 0
        try:
            self.configure(height=self._height())
        except Exception:  # headless test doubles own no Tk options
            pass
        self.render()
        if self.expanded and getattr(self, 'app', None) is not None:
            self.app.fill_island_servers()

    def tick(self):
        self.phase = (self.phase + 1) % 60
        if self.state['status'] in ('on', 'connecting'):
            self.render()

    # -- painting --------------------------------------------------------
    def render(self):
        self.delete('all')
        width = self.winfo_width() or 640
        state = self.state
        online = state['status'] == 'on'
        busy = state['status'] == 'connecting'
        if self.expanded:
            self._paint_sheet(width)
            return
        glow = 0.18 + 0.10 * math.sin(self.phase / 60 * 2 * math.pi) if online else 0
        outline = mix(SURFACE, ACCENT, glow) if online else (ACCENT2 if self.hover else BORDER)
        rounded_rect(self, 2, 2, width - 2, 70, radius=34, fill=SURFACE, outline=outline, width=2)
        dot = OK if online else (ACCENT2 if busy else DIM)
        self.create_oval(22, 30, 34, 42, fill=dot, outline='')
        if online:
            ring = 5 + 3 * (1 + math.sin(self.phase / 60 * 2 * math.pi))
            self.create_oval(28 - ring, 36 - ring, 28 + ring, 36 + ring,
                             outline=mix(SURFACE, OK, .35), width=1)
        caption = state['server'] if state['server'] not in ('', '—') else 'Сервер не выбран'
        self.create_text(48, 26, text=caption, anchor='w', fill=TEXT, font=font(12, 'bold'))
        detail = f"Время {state['uptime']}   ·   {state['speed']}" if online else 'Нажмите, чтобы выбрать сервер'
        self.create_text(48, 46, text=detail, anchor='w',
                         fill=ACCENT2 if online else MUTED, font=font(8))
        # chevron: down when closed, up when open
        cx = width - 30
        if self.expanded:
            self.create_line(cx - 6, 39, cx, 32, cx + 6, 39, fill=ACCENT2, width=2,
                             capstyle='round', joinstyle='round')
        else:
            self.create_line(cx - 6, 31, cx, 38, cx + 6, 31, fill=MUTED, width=2,
                             capstyle='round', joinstyle='round')

    def _paint_sheet(self, width):
        height = self._height()
        rounded_rect(self, 2, 2, width - 2, height - 2, radius=30, fill=SURFACE,
                     outline=BORDER, width=2)
        state = self.state
        online = state['status'] == 'on'
        self.create_text(22, 30, text='Выбор сервера', anchor='w', fill=TEXT, font=font(12, 'bold'))
        self.create_text(width - 26, 30, text='свернуть ⌃', anchor='e', fill=MUTED, font=font(8))
        detail = (f"Сейчас: {state['server']}  ·  {state['uptime']}  ·  {state['speed']}"
                  if online else 'Выберите страну из нашего списка')
        self.create_text(22, 52, text=detail, anchor='w', fill=ACCENT2 if online else MUTED,
                         font=font(8))
        self.create_line(14, 70, width - 14, 70, fill=BORDER_SOFT)
        if not self.servers:
            self.create_text(width / 2, 128, text='Список пока пуст — обновите каталог в Настройках.',
                             fill=MUTED, font=font(9))
        start, visible = self._visible_slice()
        active = state.get('key')
        for index, server in enumerate(visible):
            top = 92 + index * 44
            hovered = self.hover == ('row', start + index)
            selected = server.key == active
            fill = LIFT if selected else (SURFACE_ALT if hovered else SURFACE)
            rounded_rect(self, 14, top, width - 14, top + 40, radius=16, fill=fill,
                         outline=ACCENT if selected else '')
            self.create_text(28, top + 20, text=(server.country or '••')[:2], anchor='w',
                             fill=ACCENT2 if selected else MUTED, font=font(9, 'bold'))
            self.create_text(60, top + 20, text=server.label(), anchor='w',
                             fill=TEXT if (hovered or selected) else TEXT, font=font(10))
            if selected:
                self.create_text(width - 28, top + 20, text='●', anchor='e', fill=OK, font=font(9))
        _rows, own = self._row_rects()
        fill = ACCENT if self.hover == 'own' else SURFACE_ALT
        rounded_rect(self, own[0], own[1], own[2], own[3], radius=18, fill=fill,
                     outline='' if self.hover == 'own' else BORDER)
        self.create_text((own[0] + own[2]) / 2, (own[1] + own[3]) / 2,
                         text='+   Выбрать свой сервер',
                         fill='#170029' if self.hover == 'own' else ACCENT2, font=font(10, 'bold'))
        if len(self.servers) > 6:
            self.create_text(width - 22, height - 14, text='колесо — прокрутка',
                             anchor='e', fill=DIM, font=font(7))


def _inside(rect, x, y):
    return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]


class Drawer(tk.Canvas):
    """Left panel that slides in from the small arrow at the top-left corner.

    The panel is placed over the window content, so opening it never reflows the
    page. Items are drawn on the canvas; the arrow sits outside the panel and is
    handled by the app, which keeps the panel free of any header chrome.
    """

    WIDTH = 244
    ROW = 52

    def __init__(self, parent, items, command=None, **kwargs):
        super().__init__(parent, width=self.WIDTH, bg=parent['bg'], highlightthickness=0,
                         bd=0, cursor='hand2', **kwargs)
        self.items = list(items)      # [(key, label, glyph)]
        self.command = command
        self.active = self.items[0][0] if self.items else ''
        self.hover = None
        self.offset = -self.WIDTH     # fully hidden
        self.bind('<Button-1>', self._click)
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda e: self._hover(None))

    # -- geometry --------------------------------------------------------
    def _row_rect(self, index):
        top = 96 + index * self.ROW
        return 12, top, self.WIDTH - 6, top + self.ROW - 8

    # -- interaction -----------------------------------------------------
    def _hover(self, value):
        if self.hover != value:
            self.hover = value
            self.render()

    def _motion(self, event):
        for index in range(len(self.items)):
            if _inside(self._row_rect(index), event.x, event.y):
                self._hover(index)
                return
        self._hover(None)

    def _click(self, event):
        index = self.hover
        if index is None:
            for candidate in range(len(self.items)):
                if _inside(self._row_rect(candidate), event.x, event.y):
                    index = candidate
                    break
        if index is None:
            return
        key = self.items[index][0]
        self.active = key
        self.render()
        if callable(self.command):
            self.command(key)

    def set_active(self, key):
        if self.active != key:
            self.active = key
            self.render()

    # -- painting --------------------------------------------------------
    def render(self):
        self.delete('all')
        height = self.winfo_height() or 700
        width = self.WIDTH
        # plate: rounded on the right edge only
        rounded_rect(self, -30, 0, width, height, radius=30, fill=SURFACE, outline=BORDER)
        self.create_line(1, 0, 1, height, fill=SURFACE, width=30)
        self.create_text(24, 30, text='МЕНЮ', anchor='w', fill=DIM, font=font(8, 'bold'))
        for index, (key, label, glyph) in enumerate(self.items):
            rect = self._row_rect(index)
            selected = key == self.active
            if selected or self.hover == index:
                rounded_rect(self, *rect, radius=16,
                             fill=LIFT if selected else SURFACE_ALT, outline='')
            ink = ACCENT2 if selected else (TEXT if self.hover == index else MUTED)
            self.create_text(30, (rect[1] + rect[3]) / 2, text=glyph, anchor='w',
                             fill=ACCENT if selected else ink, font=font(11, 'bold'))
            self.create_text(58, (rect[1] + rect[3]) / 2, text=label, anchor='w',
                             fill=ink, font=font(11, 'bold' if selected else 'normal'))
        self.create_text(24, height - 26, text='Tw1gss · Тестовая сборка', anchor='w',
                         fill=DIM, font=font(8))


class Card(tk.Frame):
    """A rounded card: canvas background plus an inner frame for real widgets."""

    def __init__(self, parent, radius=22, padding=18, bg=None, fill=None, outline=None, **kwargs):
        self.bg = bg or parent['bg']
        self.fill = fill or SURFACE
        self.outline = outline or BORDER
        self.radius = radius
        self.padding = padding
        super().__init__(parent, bg=self.bg, **kwargs)
        self.canvas = tk.Canvas(self, bg=self.bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill='both', expand=True)
        self.body = tk.Frame(self.canvas, bg=self.fill)
        self.window = self.canvas.create_window((padding, padding), window=self.body, anchor='nw')
        self.canvas.bind('<Configure>', self._resize)
        self.body.bind('<Configure>', self._fit)

    def _resize(self, event):
        self.canvas.delete('plate')
        rounded_rect(self.canvas, 1, 1, event.width - 1, event.height - 1,
                     radius=self.radius, fill=self.fill, outline=self.outline, tags='plate')
        self.canvas.tag_lower('plate')
        self.canvas.itemconfigure(self.window, width=max(1, event.width - self.padding * 2))

    def _fit(self, _event=None):
        wanted = self.body.winfo_reqheight() + self.padding * 2
        self.canvas.config(height=wanted)
        self.canvas.itemconfigure(self.window, height=self.body.winfo_reqheight())


class Segmented(tk.Canvas):
    """Segmented control (like iOS) bound to a StringVar."""

    def __init__(self, parent, variable, options, command=None, height=40, **kwargs):
        super().__init__(parent, height=height, bg=parent['bg'], highlightthickness=0, bd=0, **kwargs)
        self.var = variable
        self.options = list(options)          # [(value, label), ...]
        self.command = command
        self.height = height
        self.hover = None
        self.bind('<Configure>', lambda e: self.render())
        self.bind('<Button-1>', self._click)
        self.bind('<Motion>', self._motion)
        self.var.trace_add('write', lambda *a: self.render())
        self.render()

    def _seg_width(self):
        return max(60, (self.winfo_width() or 300) / max(1, len(self.options)))

    def _motion(self, event):
        index = int(event.x // self._seg_width())
        index = min(max(index, 0), len(self.options) - 1)
        if index != self.hover:
            self.hover = index
            self.render()

    def _click(self, event):
        index = min(max(int(event.x // self._seg_width()), 0), len(self.options) - 1)
        self.var.set(self.options[index][0])
        if callable(self.command):
            self.command(self.options[index][0])

    def render(self):
        self.delete('all')
        width = self.winfo_width() or 300
        rounded_rect(self, 1, 1, width - 1, self.height - 1, radius=self.height // 2,
                     fill=SURFACE_ALT, outline=BORDER)
        step = width / max(1, len(self.options))
        for index, (value, label) in enumerate(self.options):
            selected = str(self.var.get()) == str(value)
            x1 = index * step + 3
            x2 = (index + 1) * step - 3
            if selected:
                rounded_rect(self, x1, 3, x2, self.height - 3, radius=(self.height - 6) // 2,
                             fill=ACCENT)
            self.create_text((x1 + x2) / 2, self.height / 2, text=label,
                             fill='#170029' if selected else (ACCENT2 if self.hover == index else MUTED),
                             font=font(9, 'bold'))


class Toast(tk.Canvas):
    """Non-blocking inline notice with a rounded plate."""

    def __init__(self, parent, text='', tone='info', **kwargs):
        super().__init__(parent, height=40, bg=parent['bg'], highlightthickness=0, bd=0, **kwargs)
        self.message = text
        self.tone = tone
        self.bind('<Configure>', lambda e: self.render())
        self.render()

    def show(self, text, tone='info'):
        self.message = text
        self.tone = tone
        self.render()

    def render(self):
        self.delete('all')
        if not self.message:
            self.config(height=1)
            return
        self.config(height=40)
        width = self.winfo_width() or 400
        colors = {'info': (SURFACE_ALT, ACCENT2), 'ok': (mix(SURFACE, OK, .16), OK),
                  'warn': (mix(SURFACE, DANGER, .18), DANGER)}.get(self.tone, (SURFACE_ALT, ACCENT2))
        rounded_rect(self, 1, 1, width - 1, 39, radius=14, fill=colors[0], outline='')
        self.create_text(16, 20, text=self.message[:150], anchor='w', fill=colors[1], font=font(9))


class ListRow(tk.Frame):
    """Selectable rounded list row used by the server picker."""

    def __init__(self, parent, title, subtitle='', badge='', selected=False, command=None,
                 accent=None, **kwargs):
        super().__init__(parent, bg=parent['bg'], cursor='hand2', **kwargs)
        self.title = title
        self.subtitle = subtitle
        self.badge = badge
        self.selected = selected
        self.command = command
        self.accent = accent or ACCENT
        self.hover = False
        self.canvas = tk.Canvas(self, height=62, bg=self['bg'], highlightthickness=0, bd=0)
        self.canvas.pack(fill='x')
        self.canvas.bind('<Configure>', lambda e: self.render())
        for widget in (self, self.canvas):
            widget.bind('<Button-1>', self._click)
            widget.bind('<Enter>', self._enter)
            widget.bind('<Leave>', self._leave)
        self.render()

    def _click(self, _event=None):
        if callable(self.command):
            self.command()

    def _enter(self, _event=None):
        self.hover = True
        self.render()

    def _leave(self, _event=None):
        self.hover = False
        self.render()

    def set_selected(self, value):
        self.selected = value
        self.render()

    def render(self):
        self.canvas.delete('all')
        width = self.canvas.winfo_width() or 320
        height = 62
        fill = LIFT if self.hover else (mix(SURFACE_ALT, self.accent, .12) if self.selected else SURFACE_ALT)
        rounded_rect(self.canvas, 1, 2, width - 1, height - 3, radius=16, fill=fill, outline='')
        if self.selected:
            rounded_rect(self.canvas, 1, 2, width - 1, height - 3, radius=16, fill='',
                         outline=self.accent, width=1)
        flag = self.badge or '•'
        self.canvas.create_text(22, height / 2, text=flag, anchor='w', fill=self.accent,
                                font=font(13, 'bold'))
        self.canvas.create_text(58, height / 2 - 10 if self.subtitle else height / 2,
                                text=self.title[:34], anchor='w', fill=TEXT, font=font(11, 'bold'))
        if self.subtitle:
            self.canvas.create_text(58, height / 2 + 11, text=self.subtitle[:46], anchor='w',
                                    fill=MUTED, font=font(8))
        if self.selected:
            self.canvas.create_text(width - 20, height / 2, text='✓', anchor='e',
                                    fill=self.accent, font=font(12, 'bold'))


class Page(tk.Frame):
    """Scrollable transparent page with responsive padding and wrapping."""

    def __init__(self, parent, bg=BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = tk.Canvas(self, width=6, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.body = tk.Frame(self.canvas, bg=bg)
        self.window = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.body.bind('<Configure>', self._bounds)
        self.canvas.bind('<Configure>', self._resize)
        for sequence, handler in (('<MouseWheel>', self._wheel),
                                  ('<Button-4>', lambda e: self._scroll(-1)),
                                  ('<Button-5>', lambda e: self._scroll(1))):
            self.canvas.bind_all(sequence, handler, add='+')
        self.thumb = None

    def destroy(self):
        # bind_all is global: release it, otherwise an old page keeps receiving
        # wheel events and raises after its canvas is gone.
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            try:
                self.canvas.unbind_all(sequence)
            except Exception:
                pass
        super().destroy()

    def _bounds(self, _event=None):
        height = self.body.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), height))
        self._draw_thumb()

    def _resize(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)
        self._draw_thumb()

    def _wheel(self, event):
        self._scroll(-1 if event.delta > 0 else 1)

    def _scroll(self, direction):
        if self.body.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(direction, 'units')
            self._draw_thumb()

    def _draw_thumb(self):
        self.scrollbar.delete('all')
        total = self.body.winfo_reqheight()
        view = self.canvas.winfo_height()
        if total <= view or view <= 0:
            return
        first, last = self.canvas.yview()
        self.scrollbar.create_line(3, first * view + 6, 3, max(first * view + 24, last * view - 6),
                                   fill=BORDER_SOFT, width=5, capstyle='round')
