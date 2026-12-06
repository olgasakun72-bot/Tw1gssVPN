"""Vector icon set drawn straight onto a Tk canvas.

Every icon is a line-art path measured in a 24×24 grid and scaled to the widget,
so it stays sharp at any DPI and never needs a bitmap or an upscaled PNG. The set
is intentionally VPN-flavoured: shield, globe, cloud-relay, key, gauge and arrow.
"""
import math

from theme import ACCENT2, TEXT


def _stroke(canvas, color, width):
    return {'fill': color, 'width': width, 'capstyle': 'round', 'joinstyle': 'round'}


def shield(canvas, x, y, size=24, color=TEXT, width=1.8, check=True):
    """Shield with an optional tick: security / protection."""
    s = max(1.0, size) / 24.0
    def p(px, py):
        return x + (px - 12) * s, y + (py - 12) * s
    points = [p(12, 2), p(21, 6), p(21, 13), p(12, 22), p(3, 13), p(3, 6)]
    flat = [value for point in points for value in point]
    canvas.create_polygon(flat, fill='', outline=color, smooth=True, splinesteps=24,
                          width=width * s)
    if check:
        canvas.create_line(*p(8, 12), *p(11, 15), *p(16, 9), **_stroke(canvas, color, width * s))


def globe(canvas, x, y, size=24, color=TEXT, width=1.8):
    """Meridians and parallel: another country, routing."""
    s = max(1.0, size) / 24.0
    r = 10 * s
    canvas.create_oval(x - r, y - r, x + r, y + r, outline=color, width=width * s)
    canvas.create_line(x - r, y, x + r, y, fill=color, width=width * s)
    canvas.create_oval(x - r * .45, y - r, x + r * .45, y + r, outline=color, width=width * s)
    canvas.create_arc(x - r, y - r * .55, x + r, y + r * 1.55, start=20, extent=140,
                      style='arc', outline=color, width=width * s)


def cloud(canvas, x, y, size=24, color=TEXT, width=1.8, bolt=False):
    """Relay cloud; with ``bolt`` it reads as speed."""
    s = max(1.0, size) / 24.0
    def p(px, py):
        return x + (px - 12) * s, y + (py - 12) * s
    canvas.create_arc(*p(2, 6), *p(13, 17), start=90, extent=180, style='arc',
                      outline=color, width=width * s)
    canvas.create_arc(*p(7, 4), *p(18, 15), start=0, extent=180, style='arc',
                      outline=color, width=width * s)
    canvas.create_arc(*p(12, 7), *p(22, 17), start=270, extent=180, style='arc',
                      outline=color, width=width * s)
    canvas.create_line(*p(7, 16), *p(17, 16), fill=color, width=width * s)
    if bolt:
        canvas.create_line(*p(13, 15), *p(11, 19), *p(14, 19), *p(12, 23),
                           **_stroke(canvas, color, width * s))


def power(canvas, x, y, size=24, color=TEXT, width=2.2):
    """The universal power glyph, used inside the big button."""
    s = max(1.0, size) / 24.0
    r = 8.2 * s
    canvas.create_arc(x - r, y - r, x + r, y + r, start=300, extent=300, style='arc',
                      outline=color, width=width * s)
    canvas.create_line(x, y - r * 1.35, x, y - r * 0.15, **_stroke(canvas, color, width * s))


def gauge(canvas, x, y, size=24, color=TEXT, width=1.8):
    """Speedometer arc with a needle."""
    s = max(1.0, size) / 24.0
    r = 9 * s
    canvas.create_arc(x - r, y - r, x + r, y + r, start=35, extent=110, style='arc',
                      outline=color, width=width * s)
    canvas.create_line(x, y, x + r * .55, y - r * .45, **_stroke(canvas, color, width * s))
    canvas.create_oval(x - 1.4 * s, y - 1.4 * s, x + 1.4 * s, y + 1.4 * s, fill=color, outline='')


def clock(canvas, x, y, size=24, color=TEXT, width=1.8):
    s = max(1.0, size) / 24.0
    r = 9 * s
    canvas.create_oval(x - r, y - r, x + r, y + r, outline=color, width=width * s)
    canvas.create_line(x, y - r * .55, x, y, x + r * .45, y + r * .18,
                       **_stroke(canvas, color, width * s))


def home(canvas, x, y, size=24, color=TEXT, width=1.8):
    s = max(1.0, size) / 24.0
    def p(px, py):
        return x + (px - 12) * s, y + (py - 12) * s
    canvas.create_line(*p(3, 11), *p(12, 3), *p(21, 11), **_stroke(canvas, color, width * s))
    canvas.create_line(*p(5.5, 10), *p(5.5, 20), *p(18.5, 20), *p(18.5, 10),
                       **_stroke(canvas, color, width * s))
    canvas.create_line(*p(10, 20), *p(10, 14), *p(14, 14), *p(14, 20),
                       **_stroke(canvas, color, width * s))


def sliders(canvas, x, y, size=24, color=TEXT, width=1.8):
    """Gear drawn as a slotted ring: cleaner than a many-tooth path at small sizes."""
    s = max(1.0, size) / 24.0
    outer, inner = max(2.0, 9 * s), 3.4 * s
    for index in range(8):
        angle = index * math.pi / 4
        canvas.create_line(x + math.cos(angle) * (outer - 1.6 * s), y + math.sin(angle) * (outer - 1.6 * s),
                           x + math.cos(angle) * (outer + 1.6 * s), y + math.sin(angle) * (outer + 1.6 * s),
                           **_stroke(canvas, color, width * s * 1.3))
    canvas.create_oval(x - outer, y - outer, x + outer, y + outer, outline=color, width=width * s)
    canvas.create_oval(x - inner, y - inner, x + inner, y + inner, outline=color, width=width * s)


def help_icon(canvas, x, y, size=24, color=TEXT, width=1.8):
    s = max(1.0, size) / 24.0
    r = 9 * s
    canvas.create_oval(x - r, y - r, x + r, y + r, outline=color, width=width * s)
    canvas.create_arc(x - r * .38, y - r * .62, x + r * .38, y + r * .12, start=20, extent=200,
                      style='arc', outline=color, width=width * s)
    canvas.create_line(x, y + r * .12, x, y + r * .36, **_stroke(canvas, color, width * s))
    canvas.create_oval(x - 1.1 * s, y + r * .55, x + 1.1 * s, y + r * .55 + 2.2 * s, fill=color,
                       outline='')


def close(canvas, x, y, size=24, color=TEXT, width=2.0):
    s = max(1.0, size) / 24.0
    canvas.create_line(x - 5 * s, y - 5 * s, x + 5 * s, y + 5 * s, **_stroke(canvas, color, width * s))
    canvas.create_line(x + 5 * s, y - 5 * s, x - 5 * s, y + 5 * s, **_stroke(canvas, color, width * s))


def chevron(canvas, x, y, size=24, color=TEXT, width=2.0, direction='down'):
    s = max(1.0, size) / 24.0
    if direction == 'down':
        points = (-5, -2.5, 0, 3, 5, -2.5)
    elif direction == 'up':
        points = (-5, 2.5, 0, -3, 5, 2.5)
    elif direction == 'right':
        points = (-2.5, -5, 3, 0, -2.5, 5)
    else:  # left
        points = (2.5, -5, -3, 0, 2.5, 5)
    canvas.create_line(*[x + points[i] * s if i % 2 == 0 else y + points[i] * s
                         for i in range(6)], **_stroke(canvas, color, width * s))


def plus(canvas, x, y, size=24, color=TEXT, width=2.0):
    s = max(1.0, size) / 24.0
    canvas.create_line(x - 5 * s, y, x + 5 * s, y, **_stroke(canvas, color, width * s))
    canvas.create_line(x, y - 5 * s, x, y + 5 * s, **_stroke(canvas, color, width * s))


def check(canvas, x, y, size=24, color=TEXT, width=2.2):
    s = max(1.0, size) / 24.0
    canvas.create_line(x - 5 * s, y, x - 1 * s, y + 4 * s, x + 5.5 * s, y - 4.5 * s,
                       **_stroke(canvas, color, width * s))


def external(canvas, x, y, size=24, color=TEXT, width=1.8):
    s = max(1.0, size) / 24.0
    def p(px, py):
        return x + (px - 12) * s, y + (py - 12) * s
    canvas.create_line(*p(13, 4), *p(20, 4), *p(20, 11), **_stroke(canvas, color, width * s))
    canvas.create_line(*p(20, 4), *p(11, 13), **_stroke(canvas, color, width * s))
    canvas.create_line(*p(18, 14), *p(18, 20), *p(4, 20), *p(4, 6), *p(10, 6),
                       **_stroke(canvas, color, width * s))


def dot(canvas, x, y, size=8, color=ACCENT2):
    r = size / 2
    canvas.create_oval(x - r, y - r, x + r, y + r, fill=color, outline='')


ICONS = {
    'shield': shield, 'globe': globe, 'cloud': cloud, 'power': power, 'gauge': gauge,
    'clock': clock, 'home': home, 'sliders': sliders, 'help': help_icon, 'close': close,
    'chevron': chevron, 'plus': plus, 'check': check, 'external': external, 'dot': dot,
}


def draw(canvas, name, x, y, size=24, color=TEXT, **kwargs):
    """Draw ``name`` centred on ``(x, y)``; unknown names draw the neutral dot."""
    return ICONS.get(name, dot)(canvas, x, y, size=size, color=color, **kwargs)
