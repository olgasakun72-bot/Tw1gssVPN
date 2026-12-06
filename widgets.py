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

import art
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
    """The one big control: a circular connect button with a vector power icon.

    Off it is a deep violet disc with a lavender rim; online it turns emerald and
    the ring pulses; while connecting a progress arc sweeps around it. The label
    lives inside the circle: ``Подключиться`` -> ``Подключение…`` -> ``Подключено``.
    """

    def __init__(self, parent, command=None, size=236, bg=None, **kwargs):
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
        self.phase = (self.phase + 1) % 120
        if self.state in ('on', 'connecting'):
            self.render()

    def render(self):
        self.delete('all')
        width = self.winfo_width() or self.size
        height = self.winfo_height() or self.size
        if width < 60 or height < 60:      # not laid out yet: draw at the design size
            width = height = self.size
        self.configure(width=width, height=height)
        cx, cy = width / 2, height / 2
        radius = max(28.0, min(width, height) / 2 - 12)
        online = self.state == 'on'
        busy = self.state == 'connecting'
        accent = OK if online else ACCENT2
        pulse = (math.sin(self.phase / 120 * 2 * math.pi) + 1) / 2
        # concentric halo, brighter while online
        for layer in range(3, 0, -1):
            spread = layer * 10 + (4 if self.hover else 0) + (4 * pulse if online else 0)
            self.create_oval(cx - radius - spread, cy - radius - spread,
                             cx + radius + spread, cy + radius + spread,
                             outline=mix(self.background, accent, 0.08 + 0.05 * layer), width=1)
        # disc: two flat tones instead of a heavy gradient, so it reads cleanly
        inner = mix('#3c096c' if not online else '#0f5f45', BG, 0.10)
        self.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                         fill=inner, outline=mix(accent, TEXT, .25) if self.hover else accent,
                         width=2)
        if online:
            halo = radius - 8 - 4 * pulse
            self.create_oval(cx - halo, cy - halo, cx + halo, cy + halo,
                             outline=mix(inner, OK, .45), width=1)
        if busy:
            start = -(self.phase * 3) % 360
            self.create_arc(cx - radius + 6, cy - radius + 6, cx + radius - 6, cy + radius - 6,
                            start=start, extent=90, style='arc', outline=ACCENT2, width=3)
        # vector glyph + label, both inside the circle
        art.power(self, cx, cy - radius * 0.22, size=radius * 0.78, color=TEXT, width=2.6)
        label = {'off': 'Подключиться', 'connecting': 'Подключение…', 'on': 'Подключено'}[self.state]
        self.create_text(cx, cy + radius * 0.52, text=label, fill=TEXT, font=font(13, 'bold'))
        note = {'off': 'нажмите, чтобы включить', 'connecting': 'проверяем сервер',
                'on': 'нажмите, чтобы отключить'}[self.state]
        self.create_text(cx, cy + radius * 0.52 + 20, text=note,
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
    """The Dynamic Island: a pill capsule at the top centre that expands in place.

    Collapsed it shows a shield mark, the selected server and — while online — a
    clock and a gauge. Clicking it grows a dropdown **inside the same canvas**:
    our server rows first, then ``+ Выбрать свой сервер``, then a separate
    ``Отключиться`` action while connected. There is no server list anywhere else,
    and nothing overlaps the big round button.
    """

    ROW = 46

    def __init__(self, parent, app, **kwargs):
        super().__init__(parent, height=60, bg=BG, highlightthickness=0, bd=0,
                         cursor='hand2', **kwargs)
        self.app = app
        self.state = {
            'status': 'off', 'country': '—', 'city': '', 'server': 'Сервер не выбран',
            'key': '', 'uptime': '—', 'speed': '0 КБ/с', 'route': 'Локально',
        }
        self.expanded = False
        self.servers = []
        self.hover = None
        self.scroll = 0
        self.phase = 0
        self.bind('<Configure>', lambda e: self.render())
        self.bind('<Button-1>', self._click)
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda e: self._set_hover(None))
        self.bind('<MouseWheel>', lambda e: self._scroll(-1 if e.delta and e.delta > 0 else 1))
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
        if self.state['status'] == 'on' and not self.expanded:
            self.render()

    @staticmethod
    def _format_speed(value):
        if value >= 1024:
            return f'{value / 1024:.1f} МБ/с'
        return f'{value:.0f} КБ/с'

    # -- geometry --------------------------------------------------------
    @property
    def rows_visible(self):
        return 6

    def collapsed_height(self):
        return 60

    def expanded_height(self):
        rows = max(1, min(len(self.servers), self.rows_visible))
        extra = 54 if self.state['status'] == 'on' else 0     # disconnect action row
        return int(78 + rows * self.ROW + 96 + extra)

    def _height(self):
        return self.expanded_height() if self.expanded else self.collapsed_height()

    def _row_rects(self):
        width = self.winfo_width() or 560
        rows = []
        top = 78
        for index in range(min(len(self.servers), self.rows_visible)):
            rows.append((14, top + index * self.ROW, width - 14, top + index * self.ROW + 40))
        own_top = top + min(len(self.servers), self.rows_visible) * self.ROW + 4
        own = (14, own_top, width - 14, own_top + 44)
        action = None
        if self.state['status'] == 'on':
            action_top = own_top + 52
            action = (14, action_top, width - 14, action_top + 42)
        return rows, own, action

    def _visible(self):
        start = max(0, min(self.scroll, max(0, len(self.servers) - self.rows_visible)))
        return start, self.servers[start:start + self.rows_visible]

    # -- interaction -----------------------------------------------------
    def _set_hover(self, value):
        if self.hover != value:
            self.hover = value
            self.render()

    def _motion(self, event):
        if not self.expanded:
            self._set_hover('capsule')
            return
        rows, own, action = self._row_rects()
        for index, rect in enumerate(rows):
            if _inside(rect, event.x, event.y):
                self._set_hover(('row', self.scroll + index))
                return
        if _inside(own, event.x, event.y):
            self._set_hover('own')
        elif action and _inside(action, event.x, event.y):
            self._set_hover('action')
        else:
            self._set_hover(None)

    def _scroll(self, direction):
        if not self.expanded or not self.servers:
            return
        limit = max(0, len(self.servers) - self.rows_visible)
        self.scroll = max(0, min(limit, self.scroll + (direction or 0)))
        self.render()

    def _click(self, event):
        if not self.expanded:
            self.toggle_expanded(True)
            return
        width = self.winfo_width() or 560
        if _inside((0, 0, width, 74), event.x, event.y):
            self.toggle_expanded(False)          # header closes the sheet
            return
        rows, own, action = self._row_rects()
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
        elif action and _inside(action, event.x, event.y):
            self.toggle_expanded(False)
            self.app.toggle_proxy()

    def toggle_expanded(self, value=None):
        self.expanded = bool(value) if value is not None else not self.expanded
        self.scroll = 0
        try:
            self.configure(height=self._height())
        except Exception:      # headless test doubles have no Tk options
            pass
        self.render()
        if self.expanded and getattr(self, 'app', None) is not None:
            self.app.fill_island_servers()

    def tick(self):
        self.phase = (self.phase + 1) % 60
        if self.state['status'] in ('on', 'connecting') and not self.expanded:
            self.render()

    # -- painting --------------------------------------------------------
    def render(self):
        self.delete('all')
        width = self.winfo_width() or 560
        if self.expanded:
            self._paint_sheet(width)
        else:
            self._paint_capsule(width)

    def _paint_capsule(self, width):
        state, online = self.state, self.state['status'] == 'on'
        busy = state['status'] == 'connecting'
        glow = 0.16 + 0.10 * math.sin(self.phase / 60 * 2 * math.pi) if online else 0
        outline = mix(SURFACE, OK, glow) if online else (ACCENT2 if self.hover else BORDER)
        rounded_rect(self, 2, 2, width - 2, 58, radius=28, fill=SURFACE, outline=outline, width=2)
        art.shield(self, 32, 30, size=22, color=OK if online else (ACCENT2 if busy else MUTED),
                   width=1.7, check=online)
        caption = state['server'] if state['server'] not in ('', '—') else 'Сервер не выбран'
        self.create_text(52, 22, text=caption, anchor='w', fill=TEXT, font=font(11, 'bold'))
        detail = (f"Время {state['uptime']}   ·   {state['speed']}" if online
                  else 'Нажмите — список серверов')
        self.create_text(52, 40, text=detail, anchor='w',
                         fill=ACCENT2 if online else MUTED, font=font(8))
        art.chevron(self, width - 26, 30, size=18, color=ACCENT2 if self.hover else MUTED,
                    direction='down')

    def _paint_sheet(self, width):
        height = self._height()
        state, online = self.state, self.state['status'] == 'on'
        rounded_rect(self, 2, 2, width - 2, height - 2, radius=28, fill=SURFACE,
                     outline=BORDER, width=2)
        art.globe(self, 30, 30, size=20, color=ACCENT2, width=1.6)
        self.create_text(48, 22, text='Наши серверы', anchor='w', fill=TEXT, font=font(11, 'bold'))
        subtitle = (f"Подключено · {state['uptime']} · {state['speed']}" if online
                    else 'Выберите страну — нажмите на строку')
        self.create_text(48, 40, text=subtitle, anchor='w', fill=ACCENT2 if online else MUTED,
                         font=font(8))
        art.close(self, width - 30, 32, size=18, color=MUTED)
        self.create_line(14, 60, width - 14, 60, fill=BORDER_SOFT)
        if not self.servers:
            self.create_text(width / 2, 120, text='Список пуст — нажмите «Обновить каталог» '
                                                  'на странице «Серверы».', fill=MUTED, font=font(9))
        start, visible = self._visible()
        active = state.get('key')
        for index, server in enumerate(visible):
            top = 78 + index * self.ROW
            hovered = self.hover == ('row', start + index)
            selected = server.key == active
            fill = LIFT if selected else (SURFACE_ALT if hovered else SURFACE)
            rounded_rect(self, 14, top, width - 14, top + 40, radius=14, fill=fill,
                         outline=ACCENT if selected else '')
            art.globe(self, 34, top + 20, size=17,
                      color=ACCENT2 if selected else (TEXT if hovered else MUTED), width=1.5)
            self.create_text(54, top + 20, text=server.label(), anchor='w', fill=TEXT, font=font(10))
            tail = server.country or ''
            if selected and online:
                tail = 'подключено'
            self.create_text(width - 26, top + 20, text=tail, anchor='e',
                             fill=OK if (selected and online) else DIM, font=font(8, 'bold'))
        _rows, own, action = self._row_rects()
        hovered = self.hover == 'own'
        rounded_rect(self, *own, radius=14, fill=ACCENT if hovered else SURFACE_ALT,
                     outline='' if hovered else BORDER)
        art.plus(self, own[0] + 20, (own[1] + own[3]) / 2, size=16,
                 color='#170029' if hovered else ACCENT2)
        self.create_text(own[0] + 38, (own[1] + own[3]) / 2, text='Выбрать свой сервер', anchor='w',
                         fill='#170029' if hovered else ACCENT2, font=font(10, 'bold'))
        if action:
            hovered = self.hover == 'action'
            rounded_rect(self, *action, radius=14,
                         fill=mix(SURFACE, DANGER, .22) if hovered else SURFACE_ALT, outline='')
            art.power(self, action[0] + 20, (action[1] + action[3]) / 2, size=16, color=DANGER)
            self.create_text(action[0] + 38, (action[1] + action[3]) / 2, text='Отключиться',
                             anchor='w', fill=DANGER, font=font(10, 'bold'))
        if len(self.servers) > self.rows_visible:
            self.create_text(width - 22, height - 16, text='колесо — прокрутка',
                             anchor='e', fill=DIM, font=font(7))


def _inside(rect, x, y):
    return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]


class Drawer(tk.Canvas):
    """Left panel that slides out with a real animation, plus a close button.

    The caller stacks ``backdrop`` (a dimmed, click-through shield) and this
    canvas over the window and animates ``slide`` from 0 to 1. Icons are vector
    paths from :mod:`art`, so the panel matches the rest of the interface and
    stays crisp on any DPI.
    """

    WIDTH = 268
    ROW = 54
    STEPS = 12

    def __init__(self, parent, items, command=None, background=BG, **kwargs):
        super().__init__(parent, width=self.WIDTH, bg=background, highlightthickness=0,
                         bd=0, cursor='hand2', **kwargs)
        self.background = background
        self.items = list(items)      # [(key, label, icon, hint)]
        self.command = command
        self.active = self.items[0][0] if self.items else ''
        self.hover = None
        self.slide = 0.0
        self.bind('<Button-1>', self._click)
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda e: self._hover(None))

    # -- geometry --------------------------------------------------------
    def _row_rect(self, index):
        top = 116 + index * self.ROW
        return 16, top, self.WIDTH - 12, top + self.ROW - 10

    def close_rect(self):
        return self.WIDTH - 54, 20, self.WIDTH - 20, 54

    # -- interaction -----------------------------------------------------
    def _hover(self, value):
        if self.hover != value:
            self.hover = value
            self.render()

    def _motion(self, event):
        if _inside(self.close_rect(), event.x, event.y):
            self._hover('close')
            return
        for index in range(len(self.items)):
            if _inside(self._row_rect(index), event.x, event.y):
                self._hover(index)
                return
        self._hover(None)

    def _click(self, event):
        if _inside(self.close_rect(), event.x, event.y):
            if callable(self.command):
                self.command(None)      # None means "close"
            return
        index = self.hover
        if index is None or index == 'close':
            for candidate in range(len(self.items)):
                if _inside(self._row_rect(candidate), event.x, event.y):
                    index = candidate
                    break
        if index is None or index == 'close':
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

    # -- animation -------------------------------------------------------
    def animate(self, open_state, step=0):
        target = 1.0 if open_state else 0.0
        self.slide = min(1.0, max(0.0, step / self.STEPS))
        self.render()
        if step < self.STEPS:
            self.after(16, self.animate, open_state, step + 1)
        elif not open_state:
            self.place_forget()

    # -- painting --------------------------------------------------------
    def render(self):
        self.delete('all')
        height = self.winfo_height() or 700
        # eased horizontal offset so the panel glides instead of jumping
        eased = 1 - (1 - self.slide) ** 3
        left = int(-self.WIDTH * (1 - eased))
        width = self.WIDTH + left
        self.create_rectangle(0, 0, self.WIDTH, height, outline='', fill=self.background)
        rounded_rect(self, left, 8, width, height - 8, radius=26, fill=SURFACE, outline=BORDER)
        self.create_rectangle(left, 8, left + 26, height - 8, outline='', fill=SURFACE)
        self.create_line(width, 8, width, height - 8, fill=BORDER)
        if eased < 0.35:
            return
        # header: mark + close button
        art.shield(self, left + 34, 38, size=26, color=ACCENT2, width=1.6)
        self.create_text(left + 56, 32, text='TW1GSS', anchor='w', fill=TEXT, font=font(12, 'bold'))
        self.create_text(left + 56, 48, text='VPN · DPI', anchor='w', fill=DIM, font=font(7, 'bold'))
        close = self.close_rect()
        close = (close[0] + left, close[1], close[2] + left, close[3])
        rounded_rect(self, *close, radius=17, fill=SURFACE_ALT if self.hover == 'close' else LIFT,
                     outline='')
        art.close(self, (close[0] + close[2]) / 2, (close[1] + close[3]) / 2, size=18,
                  color=TEXT if self.hover == 'close' else MUTED)
        for index, item in enumerate(self.items):
            key, label, icon, hint = item
            rect = self._row_rect(index)
            rect = (rect[0] + left, rect[1], rect[2] + left, rect[3])
            selected = key == self.active
            if selected or self.hover == index:
                rounded_rect(self, *rect, radius=16,
                             fill=LIFT if selected else SURFACE_ALT, outline='')
            ink = ACCENT2 if selected else (TEXT if self.hover == index else MUTED)
            art.draw(self, icon, rect[0] + 26, (rect[1] + rect[3]) / 2, size=20,
                     color=ACCENT if selected else ink)
            self.create_text(rect[0] + 50, (rect[1] + rect[3]) / 2 - 7, text=label, anchor='w',
                             fill=ink, font=font(11, 'bold' if selected else 'normal'))
            if hint:
                self.create_text(rect[0] + 50, (rect[1] + rect[3]) / 2 + 9, text=hint, anchor='w',
                                 fill=DIM, font=font(7))
        self.create_line(left + 20, height - 62, width - 20, height - 62, fill=BORDER_SOFT)
        self.create_text(left + 24, height - 40, text='Тестовая сборка Tw1gss',
                         anchor='w', fill=DIM, font=font(8))


class Backdrop(tk.Canvas):
    """Dimmed layer behind the drawer: keeps the page visible but not clickable."""

    def __init__(self, parent, command=None, background=BG, **kwargs):
        super().__init__(parent, bg=background, highlightthickness=0, bd=0, **kwargs)
        self.command = command
        self.opacity = 0.0
        self.bind('<Button-1>', lambda e: self.command() if callable(self.command) else None)
        self.bind('<Configure>', lambda e: self.render())

    def fade(self, open_state, step=0, steps=12):
        self.opacity = (1 - step / steps) if not open_state else (step / steps)
        self.render()
        if step < steps:
            self.after(16, self.fade, open_state, step + 1)
        elif not open_state:
            self.place_forget()

    def render(self):
        self.delete('all')
        width = self.winfo_width() or 1040
        height = self.winfo_height() or 740
        self.create_rectangle(0, 0, width, height, outline='',
                              fill=mix(BG, '#000000', 0.55 * self.opacity))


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
