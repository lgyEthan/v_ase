"""Write GIFs that store only the pixels that change between frames.

The PyPI project page replaces any picture over about 10 MB with an error
image. Recompress existing files with ``python scripts/compact_gif.py FILE...``.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import GifImagePlugin, Image, ImageSequence

PYPI_LIMIT = 9_500_000
CLEAR = 255


def _quantize(image):
    return image.quantize(CLEAR, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)


def _palette(image):
    return (image.getpalette() + [0] * 768)[:768]


def _changed_parts(frames, durations, tolerance):
    """Compare each pixel with the value it was last drawn from, so errors never add up."""
    drawn, parts = None, []
    for frame, duration in zip(frames, durations):
        rgb = np.asarray(frame.convert("RGB")).astype(np.int16)
        if drawn is None:
            drawn = rgb
            parts.append([_quantize(frame.convert("RGB")), (0, 0), {"duration": duration}])
            continue
        changed = np.abs(rgb - drawn).max(axis=2) > tolerance
        if not changed.any():
            parts[-1][2]["duration"] += duration
            continue
        rows, columns = np.flatnonzero(changed.any(1)), np.flatnonzero(changed.any(0))
        area = (slice(rows[0], rows[-1] + 1), slice(columns[0], columns[-1] + 1))
        mask = changed[area]
        colors = _quantize(Image.fromarray(rgb[area][mask].astype(np.uint8).reshape(1, -1, 3)))
        index = np.full(mask.shape, CLEAR, np.uint8)
        index[mask] = np.asarray(colors).ravel()
        part = Image.fromarray(index).convert("P")
        part.putpalette(_palette(colors))
        drawn[area][mask] = rgb[area][mask]
        parts.append([part, (int(columns[0]), int(rows[0])),
                      {"duration": duration, "transparency": CLEAR}])
    return parts


def save_compact_gif(frames, path, duration, *, limit=PYPI_LIMIT):
    """Save without loss, then allow invisible differences only while over the limit."""
    path = Path(path)
    durations = list(duration) if isinstance(duration, (list, tuple)) else [duration] * len(frames)
    for tolerance in (0, 2, 4, 6, 8):
        parts = _changed_parts(frames, durations, tolerance)
        with path.open("wb") as output:
            header = parts[0][0].copy()
            header.encoderinfo = {"loop": 0}
            for block in GifImagePlugin._get_global_header(header, {"loop": 0, "background": 0}):
                output.write(block)
            for image, offset, options in parts:
                options = {**options, "disposal": 1, "include_color_table": True}
                image.encoderinfo = options
                GifImagePlugin._write_frame_data(output, image, offset, options)
            output.write(b";")
        if path.stat().st_size <= limit:
            break
    return tolerance


def main():
    for name in sys.argv[1:]:
        path = Path(name)
        before = path.stat().st_size
        with Image.open(path) as source:
            frames, durations = [], []
            for frame in ImageSequence.Iterator(source):
                frames.append(frame.convert("RGB"))
                durations.append(frame.info["duration"])
        target = path.with_suffix(".compact")
        tolerance = save_compact_gif(frames, target, durations)
        with Image.open(target) as result:
            total = sum(frame.info["duration"] for frame in ImageSequence.Iterator(result))
        if total != sum(durations):
            raise RuntimeError(f"{path.name}: playback time changed")
        if target.stat().st_size < before:
            target.replace(path)
        else:
            target.unlink()
        print(f"{path.name}: {before:,} -> {path.stat().st_size:,} bytes, tolerance {tolerance}", flush=True)


if __name__ == "__main__":
    main()
