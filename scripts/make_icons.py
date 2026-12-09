#!/usr/bin/env python3
"""Generate every app icon from one source: assets/icon-source.png (TK mark).

Outputs (all look identical to the source mark):
* assets/logo.png — 512px brand image shipped with releases;
* assets/tw1gss.ico, assets/twigs.ico — multi-size Windows icons;
* ui/icon.png + ui/icon.svg — desktop UI favicon/mark (SVG is traced);
* mobile/android …/res/mipmap-*/ic_launcher*.png and adaptive icon layers;
* mobile/ios …/AppIcon.appiconset/app-icon.png — 1024px store icon.

The script is deterministic; run it once per design change.
"""
import colorsys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'assets' / 'icon-source.png'

GLYPH = (136, 143, 114)      # sage green sampled from the mark
BACKGROUND = (7, 11, 14)     # near-black sampled from the mark


def master(size=1024):
    image = Image.open(SOURCE).convert('RGB')
    image = image.resize((size, size), Image.LANCZOS)
    return image.filter(ImageFilter.UnsharpMask(radius=2.0, percent=110, threshold=2))


def glyph_rgba(image):
    """The mark without its background: sage strokes on transparent canvas."""
    out = Image.new('RGBA', image.size)
    src = image.load()
    dst = out.load()
    for y in range(image.size[1]):
        for x in range(image.size[0]):
            r, g, b = src[x, y]
            light = 0.299 * r + 0.587 * g + 0.114 * b
            alpha = int(max(0.0, min(1.0, (light - 30.0) / 85.0)) * 255)
            dst[x, y] = (GLYPH[0], GLYPH[1], GLYPH[2], alpha)
    return out


def rounded_icon(image, radius_ratio=0.22, circle=False):
    """Full-bleed launcher icon: dark plate, mark centred at 76% of the canvas."""
    size = image.size[0]
    plate = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    mask = Image.new('L', (size, size), 0)
    draw = ImageDraw.Draw(mask)
    if circle:
        draw.ellipse((0, 0, size - 1, size - 1), fill=255)
    else:
        radius = int(size * radius_ratio)
        draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    bg = Image.new('RGBA', (size, size), BACKGROUND + (255,))
    plate = Image.composite(bg, plate, mask)

    glyph = glyph_rgba(image)
    inner = int(size * 0.76)
    glyph = glyph.resize((inner, inner), Image.LANCZOS)
    pos = (size - inner) // 2
    plate.alpha_composite(glyph, (pos, pos))

    # soft top highlight for the glassy launcher look
    shine = Image.new('L', (size, size), 0)
    sd = ImageDraw.Draw(shine)
    sd.ellipse((-size // 4, -size // 3, size + size // 4, size // 2), fill=26)
    shine = shine.filter(ImageFilter.GaussianBlur(size // 12))
    light = Image.new('RGBA', (size, size), (255, 255, 255, 0))
    light.putalpha(shine)
    plate = Image.alpha_composite(plate, light)

    out = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    out.paste(plate, (0, 0), mask)
    return out


def adaptive_layers(image):
    """Adaptive icon: dark background layer + transparent foreground layer.

    The foreground keeps the mark inside the 66dp safe zone of the 108dp canvas.
    """
    canvas = 432
    fg = Image.new('RGBA', (canvas, canvas), (0, 0, 0, 0))
    glyph = glyph_rgba(image)
    inner = 250
    glyph = glyph.resize((inner, inner), Image.LANCZOS)
    pos = (canvas - inner) // 2
    fg.alpha_composite(glyph, (pos, pos))
    bg = Image.new('RGBA', (canvas, canvas), BACKGROUND + (255,))
    return fg, bg


def save_ico(image, path):
    sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
    image.save(path, format='ICO', sizes=sizes)


def write_svg(path):
    """Trace the mark into a crisp vector favicon (falls back to embedded PNG)."""
    try:
        import potrace
    except ImportError:
        import base64
        import io
        buffer = io.BytesIO()
        Image.open(SOURCE).convert('RGB').save(buffer, format='PNG')
        data = base64.b64encode(buffer.getvalue()).decode('ascii')
        path.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
            f'<image href="data:image/png;base64,{data}" width="256" height="256"/></svg>',
            encoding='utf-8')
        return
    image = Image.open(SOURCE).convert('L')
    bitmap = potrace.Bitmap(image.point(lambda p: 255 if p > 70 else 0))
    traced = bitmap.trace(turdsize=20, alphamax=1.0, opticurve=True, opttolerance=0.2)
    parts = []
    for curve in traced:
        start = curve.start_point
        parts.append(f'M{start.x:.1f},{start.y:.1f}')
        for segment in curve:
            end = segment.end_point
            if segment.is_corner:
                corner = segment.c
                parts.append(f'L{corner.x:.1f},{corner.y:.1f}L{end.x:.1f},{end.y:.1f}')
            else:
                c1, c2 = segment.c1, segment.c2
                parts.append(f'C{c1.x:.1f},{c1.y:.1f} {c2.x:.1f},{c2.y:.1f} {end.x:.1f},{end.y:.1f}')
        parts.append('Z')
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
        '<rect width="256" height="256" rx="44" fill="#070b0e"/>'
        f'<path fill="#888f72" fill-rule="evenodd" d="{"".join(parts)}"/></svg>',
        encoding='utf-8')


def main():
    icon = master(1024)

    (ROOT / 'assets').mkdir(exist_ok=True)
    logo = icon.resize((512, 512), Image.LANCZOS)
    logo.save(ROOT / 'assets' / 'logo.png')
    save_ico(icon, ROOT / 'assets' / 'tw1gss.ico')
    save_ico(icon, ROOT / 'assets' / 'twigs.ico')

    ui = ROOT / 'ui'
    icon.resize((64, 64), Image.LANCZOS).save(ui / 'icon.png')
    write_svg(ui / 'icon.svg')

    # Android launcher
    res = ROOT / 'mobile/android/app/src/main/res'
    densities = {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}
    for name, size in densities.items():
        folder = res / ('mipmap-' + name)
        folder.mkdir(parents=True, exist_ok=True)
        rounded_icon(icon, circle=False).resize((size, size), Image.LANCZOS).save(folder / 'ic_launcher.png')
        rounded_icon(icon, circle=True).resize((size, size), Image.LANCZOS).save(folder / 'ic_launcher_round.png')
    fg, bg = adaptive_layers(icon)
    drawable = res / 'drawable'
    drawable.mkdir(parents=True, exist_ok=True)
    fg.save(drawable / 'ic_launcher_foreground.png')
    bg.save(drawable / 'ic_launcher_background.png')

    # iOS store icon
    ios = ROOT / 'mobile/ios/Tw1gss/Assets.xcassets/AppIcon.appiconset'
    icon.save(ios / 'app-icon.png')

    print('icons generated')


if __name__ == '__main__':
    main()
