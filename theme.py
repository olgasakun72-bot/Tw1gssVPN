"""Tw1gss violet theme: colours, type scale and adaptive widget helpers.

One place for every visual constant so the whole interface can be restyled
without touching logic. The palette follows the requested violet ramp
(#10002b) … (#e0aaff); accents are used sparsely and deliberately:

* ``BG``      page background, deepest violet;
* ``SURFACE`` cards and the Dynamic Island;
* ``LIFT``    raised controls (chips, inputs, pills);
* ``ACCENT``  primary action and active state;
* ``ACCENT2`` secondary highlight (speed, sparkline, links);
* ``MUTED``   supporting text that still passes contrast on ``SURFACE``.
"""
try:  # Tk is present in every shipped build; tests may run without it.
    from tkinter import font as tkfont
except ImportError:  # pragma: no cover - headless test environments
    tkfont = None

# --- palette ---------------------------------------------------------------
PALETTE = ['#10002b', '#240046', '#3c096c', '#5a189a', '#7b2cbf', '#9d4edd', '#c77dff', '#e0aaff']

BG = '#10002b'
SURFACE = '#1b0136'
SURFACE_ALT = '#240046'
LIFT = '#2d0a52'
BORDER = '#3c096c'
BORDER_SOFT = '#4a1080'
ACCENT = '#c77dff'
ACCENT_DEEP = '#7b2cbf'
ACCENT2 = '#e0aaff'
TEXT = '#f5edff'
MUTED = '#b9a3d6'
DIM = '#8d76ad'
DANGER = '#ff6b9d'
OK = '#9dffcf'

# --- typography ------------------------------------------------------------
FONTS = ('Segoe UI', 'Inter', 'SF Pro Display', 'Helvetica Neue', 'DejaVu Sans')

# Breakpoints in pixels: compact phones, tablets, desktop, wide desktop.
BP_COMPACT = 560
BP_MEDIUM = 820
BP_WIDE = 1180


def font(size=10, weight='normal'):
    return (FONTS[0], size, weight)


def pick_font(root):
    """Choose the first installed family from ``FONTS`` (Windows/macOS/Linux)."""
    if tkfont is None:
        return FONTS[0]
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        return FONTS[0]
    for family in FONTS:
        if family in available:
            return family
    return FONTS[0]


def mix(color, other, amount):
    """Blend two hex colours; amount 0 → color, 1 → other."""
    def parts(value):
        value = value.lstrip('#')
        return [int(value[i:i + 2], 16) for i in (0, 2, 4)]
    a, b = parts(color), parts(other)
    blended = [round(a[i] + (b[i] - a[i]) * amount) for i in range(3)]
    return '#%02x%02x%02x' % tuple(max(0, min(255, c)) for c in blended)


def shade(color, amount):
    """Lighten (amount > 0) or darken (amount < 0) a colour."""
    target = '#ffffff' if amount > 0 else '#000000'
    return mix(color, target, abs(amount))


def breakpoint_for(width):
    if width < BP_COMPACT:
        return 'compact'
    if width < BP_MEDIUM:
        return 'medium'
    if width < BP_WIDE:
        return 'desktop'
    return 'wide'


def rounded_rect(canvas, x1, y1, x2, y2, radius=18, **kwargs):
    """Draw a smooth rounded rectangle on a canvas and return its item id."""
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


class StyleBook:
    """ttk styling for the violet theme (clam-based, no native gradients)."""

    def __init__(self, root, family):
        self.root = root
        self.family = family
        self.style = None

    def apply(self):
        from tkinter import ttk
        self.style = ttk.Style(self.root)
        self.style.theme_use('clam')
        f = self.family
        self.style.configure('.', background=SURFACE, foreground=TEXT, font=(f, 10))
        self.style.configure('TFrame', background=SURFACE)
        self.style.configure('Card.TFrame', background=SURFACE, relief='flat')
        self.style.configure('TLabel', background=SURFACE, foreground=TEXT, font=(f, 10))
        self.style.configure('Muted.TLabel', background=SURFACE, foreground=MUTED, font=(f, 9))
        self.style.configure('Title.TLabel', background=SURFACE, foreground=TEXT, font=(f, 22, 'bold'))
        self.style.configure('Subtitle.TLabel', background=SURFACE, foreground=MUTED, font=(f, 10))
        self.style.configure('Chip.TLabel', background=LIFT, foreground=ACCENT2, font=(f, 9, 'bold'))
        self.style.configure('TButton', background=LIFT, foreground=TEXT, font=(f, 10, 'bold'),
                             padding=(14, 9), borderwidth=0, focusthickness=0, relief='flat')
        self.style.map('TButton',
                       background=[('active', shade(LIFT, .12)), ('disabled', mix(LIFT, BG, .5))],
                       foreground=[('disabled', DIM)])
        self.style.configure('Accent.TButton', background=ACCENT, foreground='#1a0030')
        self.style.map('Accent.TButton',
                       background=[('active', ACCENT2), ('pressed', ACCENT_DEEP),
                                   ('disabled', mix(ACCENT, BG, .6))],
                       foreground=[('disabled', '#4a3568')])
        self.style.configure('Ghost.TButton', background=SURFACE_ALT, foreground=ACCENT2)
        self.style.map('Ghost.TButton', background=[('active', LIFT)])
        self.style.configure('TEntry', fieldbackground=LIFT, foreground=TEXT, insertcolor=ACCENT,
                             bordercolor=BORDER_SOFT, lightcolor=BORDER_SOFT, darkcolor=BORDER_SOFT,
                             padding=8, borderwidth=1)
        self.style.map('TEntry', bordercolor=[('focus', ACCENT)],
                       fieldbackground=[('disabled', mix(LIFT, BG, .6))])
        self.style.configure('TCombobox', fieldbackground=LIFT, background=LIFT, foreground=TEXT,
                             arrowcolor=ACCENT2, bordercolor=BORDER_SOFT, lightcolor=BORDER_SOFT,
                             darkcolor=BORDER_SOFT, padding=7, relief='flat')
        self.style.map('TCombobox', fieldbackground=[('readonly', LIFT), ('disabled', mix(LIFT, BG, .6))],
                       foreground=[('readonly', TEXT), ('disabled', DIM)])
        self.style.configure('TCheckbutton', background=SURFACE, foreground=TEXT, font=(f, 10))
        self.style.map('TCheckbutton', background=[('active', SURFACE)],
                       indicatorcolor=[('selected', ACCENT), ('!selected', LIFT)])
        self.style.configure('TSwitch.TCheckbutton', background=SURFACE, foreground=TEXT,
                             font=(f, 10, 'bold'))
        self.style.configure('TRadiobutton', background=SURFACE, foreground=TEXT, font=(f, 10))
        self.style.map('TRadiobutton', background=[('active', SURFACE)],
                       indicatorcolor=[('selected', ACCENT), ('!selected', LIFT)])
        self.style.configure('Vertical.TScrollbar', background=SURFACE_ALT, troughcolor=BG,
                             bordercolor=BG, arrowcolor=MUTED, relief='flat')
        self.style.configure('TNotebook', background=BG, borderwidth=0)
        self.style.configure('TNotebook.Tab', background=SURFACE_ALT, foreground=MUTED,
                             padding=(16, 9), font=(f, 10, 'bold'))
        self.style.map('TNotebook.Tab', background=[('selected', LIFT)],
                       foreground=[('selected', ACCENT2)])
        self.style.configure('TProgressbar', background=ACCENT, troughcolor=SURFACE_ALT,
                             bordercolor=SURFACE_ALT, lightcolor=ACCENT, darkcolor=ACCENT)
        self.root.option_add('*TCombobox*Listbox.background', LIFT)
        self.root.option_add('*TCombobox*Listbox.foreground', TEXT)
        self.root.option_add('*TCombobox*Listbox.selectBackground', ACCENT_DEEP)
        self.root.option_add('*TCombobox*Listbox.selectForeground', TEXT)
        return self.style
