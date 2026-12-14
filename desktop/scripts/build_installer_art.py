"""Render installer and startup artwork from the castle app icon.

Writes, relative to desktop/:
  assets/installer-sidebar.bmp   NSIS welcome/finish image (164x314)
  assets/installer-header.bmp    NSIS page header image (150x57)
  assets/installer-art/          The same two images for each display scale,
                                 100% to 300%, chosen by the installer at run time
  assets/dmg-background.png      macOS disk image window (660x420)
  assets/dmg-background@2x.png   Retina variant
  splash/icon.png                Startup window artwork (256x256)

Requires Pillow. Fonts fall back to Pillow's default when the platform UI
fonts are unavailable; run on Windows or macOS for the shipped artwork.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
ICON = ASSETS / "icon.png"

FONT_CANDIDATES = {
    "regular": ["C:/Windows/Fonts/segoeui.ttf", "/System/Library/Fonts/SFNS.ttf",
                "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "semibold": ["C:/Windows/Fonts/seguisb.ttf", "/System/Library/Fonts/SFNS.ttf",
                 "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "bold": ["C:/Windows/Fonts/segoeuib.ttf", "/System/Library/Fonts/SFNS.ttf",
             "/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
}


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in FONT_CANDIDATES[weight]:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size)


def vertical_gradient(size, top, bottom) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        draw.line([(0, y), (width, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    return image


def lattice(image: Image.Image, spacing: float, radius: float, color, fade_from: float = 0.0) -> None:
    """Faint triangular lattice, like a (111) surface seen from above."""
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    width, height = image.size
    row = spacing * math.sqrt(3) / 2
    for j in range(int(height / row) + 2):
        y = j * row
        alpha_scale = max(0.0, min(1.0, (y / height - fade_from) / max(1e-6, 1 - fade_from)))
        for i in range(int(width / spacing) + 2):
            x = i * spacing + (spacing / 2 if j % 2 else 0)
            alpha = round(color[3] * alpha_scale)
            if alpha:
                draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=(*color[:3], alpha))
    image.paste(overlay, (0, 0), overlay)


def icon(size: int) -> Image.Image:
    return Image.open(ICON).convert("RGBA").resize((size, size), Image.LANCZOS)


def paste_with_glow(base: Image.Image, art: Image.Image, at, glow=(255, 214, 140), strength=90) -> None:
    halo = Image.new("RGBA", base.size, (0, 0, 0, 0))
    mask = art.split()[3].point(lambda a: strength if a > 8 else 0)
    tint = Image.new("RGBA", art.size, (*glow, 255))
    halo.paste(tint, at, mask)
    halo = halo.filter(ImageFilter.GaussianBlur(art.width / 9))
    base.paste(halo, (0, 0), halo)
    base.paste(art, at, art)


def centered_text(draw, y, text, fnt, fill, width):
    box = draw.textbbox((0, 0), text, font=fnt)
    draw.text(((width - (box[2] - box[0])) / 2 - box[0], y), text, font=fnt, fill=fill)


# Display scales (percent) the Windows installer ships artwork for. The
# installer picks the smallest that covers the image control and shows it
# without enlarging it, so the artwork stays sharp on high-DPI displays.
INSTALLER_SCALES = (100, 125, 150, 175, 200, 225, 250, 300)
SIDEBAR_SIZE = (164, 314)
HEADER_SIZE = (150, 57)


def supersampled(size, scale, draw_at):
    """Draw at twice the final resolution, then reduce for clean edges."""
    width, height = round(size[0] * scale), round(size[1] * scale)
    s = scale * 2
    image = draw_at(s, (round(size[0] * s), round(size[1] * s)))
    return image.resize((width, height), Image.LANCZOS).convert("RGB")


def sidebar(version: str, scale: float = 1.0) -> Image.Image:
    def draw_at(s, size):
        width, height = size
        image = vertical_gradient(size, (17, 22, 36), (30, 40, 68)).convert("RGBA")
        lattice(image, 13 * s, 1.6 * s, (150, 175, 230, 70), fade_from=0.25)
        art = icon(round(116 * s))
        paste_with_glow(image, art, ((width - art.width) // 2, round(30 * s)))
        draw = ImageDraw.Draw(image)
        centered_text(draw, 156 * s, "v_ase", font("bold", round(27 * s)), (255, 255, 255), width)
        centered_text(draw, 194 * s, "Atomistic structures,", font("regular", round(12 * s)), (186, 197, 222), width)
        centered_text(draw, 210 * s, "viewed and edited", font("regular", round(12 * s)), (186, 197, 222), width)
        draw.rounded_rectangle([46 * s, 248 * s, width - 46 * s, 270 * s], radius=11 * s,
                               outline=(120, 140, 190), width=max(1, round(s)))
        centered_text(draw, 251 * s, f"Version {version}", font("semibold", round(11 * s)), (214, 222, 240), width)
        return image
    return supersampled(SIDEBAR_SIZE, scale, draw_at)


def header(scale: float = 1.0) -> Image.Image:
    def draw_at(s, size):
        width, height = size
        image = Image.new("RGBA", size, (255, 255, 255, 255))
        art = icon(round(46 * s))
        image.paste(art, (width - round(52 * s), round(5 * s)), art)
        draw = ImageDraw.Draw(image)
        fnt = font("bold", round(17 * s))
        box = draw.textbbox((0, 0), "v_ase", font=fnt)
        draw.text((width - 58 * s - (box[2] - box[0]) - box[0], 16 * s), "v_ase", font=fnt, fill=(24, 30, 46))
        return image
    return supersampled(HEADER_SIZE, scale, draw_at)

def dmg_background(scale: int) -> Image.Image:
    width, height = 660 * scale, 420 * scale
    image = vertical_gradient((width, height), (250, 251, 253), (236, 240, 247)).convert("RGBA")
    lattice(image, 22 * scale, 1.3 * scale, (120, 140, 180, 34), fade_from=0.55)
    draw = ImageDraw.Draw(image)
    centered_text(draw, 34 * scale, "Install v_ase", font("bold", 26 * scale), (24, 30, 46), width)
    centered_text(draw, 72 * scale, "Drag the app onto the Applications folder.", font("regular", 14 * scale), (88, 98, 120), width)
    # Arrow between the two icon slots (app at x=180, Applications at x=480).
    y = 210 * scale
    x0, x1 = 262 * scale, 398 * scale
    color = (58, 108, 220, 255)
    draw.line([(x0, y), (x1 - 14 * scale, y)], fill=color, width=5 * scale)
    draw.polygon([(x1, y), (x1 - 22 * scale, y - 13 * scale), (x1 - 22 * scale, y + 13 * scale)], fill=color)
    centered_text(draw, 338 * scale, "Then open v_ase from Launchpad. A short guided tour is offered on first launch.",
                  font("regular", 12 * scale), (110, 120, 140), width)
    return image.convert("RGB")


def main() -> int:
    if not ICON.is_file():
        print(f"Missing {ICON}", file=sys.stderr)
        return 1
    import json
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    sidebar(version).save(ASSETS / "installer-sidebar.bmp")
    header().save(ASSETS / "installer-header.bmp")
    art = ASSETS / "installer-art"
    art.mkdir(exist_ok=True)
    for percent in INSTALLER_SCALES:
        sidebar(version, percent / 100).save(art / f"sidebar-{percent}.bmp")
        header(percent / 100).save(art / f"header-{percent}.bmp")
    dmg_background(1).save(ASSETS / "dmg-background.png", optimize=True)
    dmg_background(2).save(ASSETS / "dmg-background@2x.png", optimize=True)
    (ROOT / "splash").mkdir(exist_ok=True)
    icon(256).save(ROOT / "splash" / "icon.png", optimize=True)
    print("Installer artwork written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
