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
    """The Dynamic Island: server picker, country, uptime and live speed.

    A single canvas keeps the capsule, text and hit areas perfectly aligned and
    lets the layout collapse gracefully: on narrow screens it stacks into three
    rows, on wide screens it shows country, timer, speed and sparkline side by
    side.
    """

    def __init__(self, parent, app, **kwargs):
        super().__init__(parent, height=76, bg=BG, highlightthickness=0, bd=0, **kwargs)
        self.app = app
        self.state = {
            'status': 'off', 'country': '—', 'city': '', 'server': 'Выбрать сервер',
            'uptime': '—', 'speed': '0', 'route': 'Локально',
        }
        self.hover_zone = None
        self.speed_history = []
        self.phase = 0
        self.bind('<Configure>', lambda e: self.render())
        self.bind('<Button-1>', self._click)
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda e: self._set_hover(None))

    # -- data ------------------------------------------------------------
    def set_state(self, **kwargs):
        self.state.update({k: v for k, v in kwargs.items() if v is not None})
        self.render()

    def push_speed(self, value):
        self.speed_history = (self.speed_history + [max(0.0, value)])[-24:]
        self.state['speed'] = self._format_speed(value)
        self.render()

    @staticmethod
    def _format_speed(value):
        if value >= 1024:
            return f'{value / 1024:.1f} МБ/с'
        return f'{value:.0f} КБ/с'

    # -- layout ----------------------------------------------------------
    def _layout(self):
        width = self.winfo_width() or 640
        compact = width < 560
        return width, compact

    def _zones(self):
        """Return hit rectangles for the server picker and the action button."""
        width, compact = self._layout()
        margin = 6
        if compact:
            return (margin, margin, width - margin, 38), (margin, 42, width - margin, 70)
        return (margin, margin, width * 0.62, 70), (width * 0.62, 12, width - margin, 64)

    def _set_hover(self, zone):
        if self.hover_zone != zone:
            self.hover_zone = zone
            self.render()

    def _motion(self, event):
        picker, action = self._zones()
        self._set_hover('picker' if _inside(picker, event.x, event.y) else
                        ('action' if _inside(action, event.x, event.y) else None))

    def _click(self, event):
        picker, action = self._zones()
        if _inside(picker, event.x, event.y):
            self.app.open_server_picker()
        elif _inside(action, event.x, event.y):
            self.app.toggle_proxy()

    def tick(self):
        self.phase = (self.phase + 1) % 60
        if self.state['status'] == 'on':
            self.render()

    def render(self):
        self.delete('all')
        width, compact = self._layout()
        height = 76 if not compact else 76
        state = self.state
        online = state['status'] == 'on'
        busy = state['status'] == 'connecting'
        # capsule
        glow = 0.20 + 0.12 * math.sin(self.phase / 60 * 2 * math.pi) if online else 0
        outline = mix(SURFACE, ACCENT, glow) if online else BORDER
        rounded_rect(self, 2, 2, width - 2, height - 2, radius=36,
                     fill=SURFACE, outline=outline, width=2)
        # status dot
        dot_color = OK if online else (ACCENT2 if busy else DIM)
        self.create_oval(20, height / 2 - 5, 30, height / 2 + 5, fill=dot_color, outline='')
        if online:
            ring = 7 + 3 * (1 + math.sin(self.phase / 60 * 2 * math.pi))
            self.create_oval(25 - ring, height / 2 - ring, 25 + ring, height / 2 + ring,
                             outline=mix(SURFACE, OK, .35), width=1)
        if compact:
            self._render_compact(width, state, online, busy)
        else:
            self._render_wide(width, height, state, online, busy)

    def _render_compact(self, width, state, online, busy):
        caption = state['country'] if state['country'] not in ('', '—') else state['server']
        self.create_text(46, 21, text=caption, anchor='w', fill=TEXT, font=font(12, 'bold'))
        detail = f"{state['uptime']}  ·  {state['speed']}" if online else state['route']
        self.create_text(width - 20, 21, text=detail, anchor='e', fill=MUTED, font=font(9))
        picker, action = self._zones()
        fill = ACCENT if self.hover_zone == 'action' else SURFACE_ALT
        rounded_rect(self, picker[0], 40, width - picker[0], 70, radius=15,
                     fill=fill, outline='')
        self.create_text(width / 2, 55, text=self._action_text(online, busy),
                         fill='#170029' if self.hover_zone == 'action' else ACCENT2,
                         font=font(10, 'bold'))

    def _render_wide(self, width, height, state, online, busy):
        picker, action = self._zones()
        caption = state['country'] if state['country'] not in ('', '—') else 'Сервер не выбран'
        if state['city']:
            caption = f"{state['city']}, {state['country']}"
        self.create_text(46, height / 2 - 12, text=caption, anchor='w', fill=TEXT,
                         font=font(14, 'bold'))
        hint = 'Нажмите, чтобы выбрать сервер' if not online else state['server']
        self.create_text(46, height / 2 + 12, text=hint, anchor='w', fill=MUTED, font=font(9))
        # live numbers
        metrics_x = max(width * 0.50, 320)
        labels = [('ВРЕМЯ', state['uptime'] if online else '—'),
                  ('СКОРОСТЬ', state['speed'] if online else '—'),
                  ('МАРШРУТ', 'Через сервер' if online else state['route'])]
        step = (action[0] - metrics_x - 24) / len(labels)
        for index, (title, value) in enumerate(labels):
            x = metrics_x + index * step
            if x < 0:
                continue
            self.create_text(x, height / 2 - 12, text=title, anchor='w', fill=DIM, font=font(7, 'bold'))
            self.create_text(x, height / 2 + 8, text=value, anchor='w',
                             fill=ACCENT2 if index == 1 else TEXT, font=font(11, 'bold'))
        # action pill
        fill = ACCENT if self.hover_zone == 'action' else SURFACE_ALT
        rounded_rect(self, action[0], action[1], action[2], action[3], radius=26,
                     fill=fill, outline='')
        self.create_text((action[0] + action[2]) / 2, (action[1] + action[3]) / 2,
                         text=self._action_text(online, busy),
                         fill='#170029' if self.hover_zone == 'action' else ACCENT2,
                         font=font(11, 'bold'))

    @staticmethod
    def _action_text(online, busy):
        if busy:
            return 'Подключение…'
        return 'Отключить' if online else 'Подключиться'


def _inside(rect, x, y):
    return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]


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
