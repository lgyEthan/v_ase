"""Exercise all video formats with the application bundle's Python and encoder."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys

from PIL import Image

from v_ase.export import resolve_video_encoder
from v_ase.video_frames import VideoFrameEncoder


def main():
    executable = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    expected = Path(sys.prefix).parent / "video" / executable
    encoder = Path(resolve_video_encoder()).resolve()
    if encoder != expected.resolve(strict=True):
        raise RuntimeError("Video export did not select the packaged encoder")
    config = subprocess.check_output([str(encoder), "-buildconf"], stderr=subprocess.STDOUT, text=True, timeout=30)
    if "--enable-nonfree" in config or not all(
        flag in config for flag in ("--enable-gpl", "--enable-libx264", "--disable-network")
    ):
        raise RuntimeError("Unexpected video encoder build configuration")
    images = []
    for color in ("red", "lime"):
        with BytesIO() as handle:
            Image.new("RGB", (64, 64), color).save(handle, "PNG")
            images.append(handle.getvalue())
    for kind in ("mov", "avi", "gif"):
        session = VideoFrameEncoder(64, 64, 12, 2, kind)
        try:
            for index, image in enumerate(images):
                session.append(index, image)
            path, _, _ = session.finish()
            if kind == "gif":
                with Image.open(path) as decoded:
                    if decoded.size != (64, 64) or decoded.n_frames != len(images):
                        raise RuntimeError("GIF: incorrect dimensions or frame count")
                    frames = []
                    for index in range(decoded.n_frames):
                        decoded.seek(index)
                        frames.append(decoded.convert("RGB").tobytes())
                    raw = b"".join(frames)
            else:
                raw = subprocess.check_output([
                    str(encoder), "-v", "error", "-i", path,
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
                ], timeout=30)
            frame_bytes = 64 * 64 * 3
            if len(raw) != 2 * frame_bytes:
                raise RuntimeError(f"{kind}: incorrect dimensions or frame count")
            for index in range(2):
                start = index * frame_bytes
                if min(raw[start + index:start + frame_bytes:3]) < 220:
                    raise RuntimeError(f"{kind}: incorrect frame order or color")
        finally:
            if not session.closed:
                session.abort()
            Path(session.path).unlink(missing_ok=True)
        print(f"{kind.upper()} export: two 64 × 64 frames decoded in order", flush=True)


if __name__ == "__main__":
    main()
