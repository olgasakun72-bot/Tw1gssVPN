"""Offline checks for the violet theme and the widget layer.

Tk is not available in every environment, so these tests exercise the pure
helpers (palette, blending, breakpoints) and the canvas drawing of the Dynamic
Island against a minimal fake canvas. Real widget lifecycle tests live in
``test_ui.py``.
"""
import unittest

import theme
from theme import breakpoint_for, mix, rounded_rect, shade
from widgets import Island


class ThemeTests(unittest.TestCase):
    def test_palette_matches_the_requested_violet_ramp(self):
        self.assertEqual(theme.PALETTE, ['#10002b', '#240046', '#3c096c', '#5a189a',
                                        '#7b2cbf', '#9d4edd', '#c77dff', '#e0aaff'])
        self.assertEqual(theme.BG, theme.PALETTE[0])
        self.assertEqual(theme.SURFACE_ALT, theme.PALETTE[1])
        self.assertEqual(theme.BORDER, theme.PALETTE[2])
        self.assertEqual(theme.ACCENT, theme.PALETTE[6])
        self.assertEqual(theme.ACCENT2, theme.PALETTE[7])

    def test_mix_and_shade(self):
        self.assertEqual(mix('#000000', '#ffffff', 0.5), '#808080')
        self.assertEqual(mix('#10002b', '#10002b', 1), '#10002b')
        self.assertEqual(shade('#7b2cbf', 0), '#7b2cbf')
        self.assertGreater(int(shade('#7b2cbf', .3)[1:3], 16), 0x7b)
        self.assertLess(int(shade('#7b2cbf', -.5)[1:3], 16), 0x7b)

    def test_breakpoints_cover_phone_to_ultrawide(self):
        self.assertEqual(breakpoint_for(360), 'compact')
        self.assertEqual(breakpoint_for(559), 'compact')
        self.assertEqual(breakpoint_for(560), 'medium')
        self.assertEqual(breakpoint_for(900), 'desktop')
        self.assertEqual(breakpoint_for(2560), 'wide')

    def test_text_contrast_on_surface(self):
        def luminance(color):
            color = color.lstrip('#')
            values = [int(color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
            return .2126 * values[0] + .7152 * values[1] + .0722 * values[2]
        def ratio(a, b):
            low, high = sorted((luminance(a), luminance(b)))
            return (high + .05) / (low + .05)
        self.assertGreaterEqual(ratio(theme.TEXT, theme.SURFACE), 7)
        self.assertGreaterEqual(ratio(theme.MUTED, theme.SURFACE), 4.5)
        self.assertGreaterEqual(ratio(theme.ACCENT2, theme.BG), 7)


class FakeCanvas:
    """Records canvas calls; enough to draw the island without a display."""

    def __init__(self, width=640):
        self.width = width
        self.items = []
        self._last = {}

    def winfo_width(self):
        return self.width

    def delete(self, *_):
        self.items.clear()

    def create_polygon(self, points, **kwargs):
        self.items.append(('polygon', tuple(points), kwargs))

    def create_oval(self, *args, **kwargs):
        self.items.append(('oval', args, kwargs))

    def create_arc(self, *args, **kwargs):
        self.items.append(('arc', args, kwargs))

    def create_line(self, *args, **kwargs):
        self.items.append(('line', args, kwargs))

    def create_rectangle(self, *args, **kwargs):
        self.items.append(('rectangle', args, kwargs))

    def create_text(self, x, y, text='', **kwargs):
        self.items.append(('text', (x, y), {**kwargs, 'text': text}))

    def config(self, **_):
        pass

    def configure(self, **_):
        pass

    def texts(self):
        return [item[2]['text'] for item in self.items if item[0] == 'text']


def draw_island(width=640, servers=()):
    canvas = FakeCanvas(width)
    island = Island.__new__(Island)
    island.winfo_width = lambda: width
    island.winfo_height = lambda: 700
    island.delete = canvas.delete
    for name in ('create_polygon', 'create_oval', 'create_arc', 'create_line',
                 'create_rectangle', 'create_text'):
        setattr(island, name, getattr(canvas, name))
    island.state = {'status': 'off', 'country': '—', 'city': '', 'server': 'Сервер не выбран',
                    'key': '', 'uptime': '—', 'speed': '0 КБ/с', 'route': 'Локально'}
    island.hover = None
    island.expanded = False
    island.phase = 0
    island.scroll = 0
    island.servers = list(servers)
    return island, canvas


class FakeServer:
    def __init__(self, country, city):
        self.country = country
        self.city = city
        self.key = f'{city}.example:1080'

    def label(self):
        return f'{self.city} · {self.country}'


class IslandTests(unittest.TestCase):
    def test_collapsed_island_shows_the_server_and_a_chevron(self):
        island, canvas = draw_island(640)
        island.render()
        texts = canvas.texts()
        self.assertIn('Сервер не выбран', texts)
        self.assertIn('Нажмите — список серверов', texts)
        # the only control is the capsule itself: no Connect/Disconnect pill inside
        self.assertNotIn('Подключиться', texts)
        self.assertNotIn('Отключить', texts)
        self.assertTrue(any(item[0] == 'polygon' for item in canvas.items))

    def test_clicking_the_capsule_expands_the_dropdown(self):
        island, canvas = draw_island(640, [FakeServer('DE', 'Berlin'), FakeServer('NL', 'Meppel')])
        island.render()
        island._click(type('E', (), {'x': 100, 'y': 30})())
        self.assertTrue(island.expanded)
        texts = canvas.texts()
        self.assertIn('Наши серверы', texts)
        self.assertIn('Berlin · DE', texts)
        self.assertIn('Meppel · NL', texts)
        # own server row is always last, below our list
        self.assertTrue(any('свой сервер' in text.lower() for text in texts))

    def test_expanded_rows_map_to_servers_and_own_row(self):
        servers = [FakeServer('DE', 'Berlin'), FakeServer('NL', 'Meppel')]
        island, _canvas = draw_island(640, servers)
        island.expanded = True
        rows, own, action = island._row_rects()
        self.assertEqual(len(rows), 2)
        self.assertGreater(own[1], rows[-1][3])
        self.assertIsNone(action)          # no disconnect row while offline
        island.scroll = 0
        self.assertEqual(island._visible()[1], servers)

    def test_online_island_shows_uptime_and_speed_without_a_disconnect_button(self):
        island, canvas = draw_island(900)
        island.state.update({'status': 'on', 'country': 'DE', 'city': 'Frankfurt',
                             'uptime': '00:12:34', 'speed': '512 КБ/с', 'server': 'Berlin · DE'})
        island.render()
        texts = canvas.texts()
        self.assertIn('Berlin · DE', texts)
        self.assertTrue(any('00:12:34' in text and '512 КБ/с' in text for text in texts))
        self.assertNotIn('Отключить', texts)

    def test_speed_formatting(self):
        self.assertEqual(Island._format_speed(0), '0 КБ/с')
        self.assertEqual(Island._format_speed(999), '999 КБ/с')
        self.assertEqual(Island._format_speed(2048), '2.0 МБ/с')


class RoundedRectTests(unittest.TestCase):
    def test_rounded_rect_stays_inside_bounds_and_caps_radius(self):
        canvas = FakeCanvas()
        rounded_rect(canvas, 0, 0, 100, 40, radius=64, fill='#000000')
        points = canvas.items[0][1]
        self.assertGreaterEqual(min(points[0::2]), 0)
        self.assertLessEqual(max(points[0::2]), 100)
        self.assertGreaterEqual(min(points[1::2]), 0)
        self.assertLessEqual(max(points[1::2]), 40)


if __name__ == '__main__':
    unittest.main()
