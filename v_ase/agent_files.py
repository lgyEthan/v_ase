"""The one folder an AI may use, and its files by relative path.

The person chooses the folder where v_ase was started,
or the Help menu of the desktop app. Nothing outside it can be named.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from .session import get_session

def _write(folder: Path, name: str, data: bytes, overwrite: bool) -> Path:
    target = folder / name
    if target.is_symlink() or target.exists() and not target.is_file():
        raise HTTPException(status_code=403, detail=f"{name} is not a regular file.")
    if not overwrite:
        try:
            with target.open("xb") as stream:
                stream.write(data)
        except FileExistsError as exc:
            raise HTTPException(
                status_code=409,
                detail=f"{name} already exists. Choose another name, or set overwrite "
                "if the person wants to replace it.",
            ) from exc
        return target
    handle, staged = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        if target.exists():
            os.chmod(staged, target.stat().st_mode & 0o777)
        os.replace(staged, target)
    except BaseException:
        Path(staged).unlink(missing_ok=True)
        raise
    return target


def install(app, resolve, limit):
    """``resolve`` keeps every path inside the shared folder."""

    @app.get("/api/ai/folder/session/{session_id}")
    async def folder(session_id: str):
        return {"root": str(resolve(get_session(session_id), "", require_directory=True))}

    def described(path, root):
        info = path.stat()
        return {"name": path.name, "path": path.relative_to(root).as_posix(),
                "size": info.st_size, "modified": round(1000 * info.st_mtime)}

    @app.get("/api/files/{session_id}/content")
    async def read(session_id: str, path: str, stat: bool = False):
        session = get_session(session_id)
        if any(part.startswith(".") and part not in (".", "..") for part in Path(path).parts):
            raise HTTPException(status_code=403, detail="Hidden files are not shared.")
        source = resolve(session, path, require_file=True)
        if stat:
            return described(source, resolve(session, "", require_directory=True))
        return FileResponse(source, media_type="application/octet-stream",
                            headers={"Cache-Control": "no-store"})

    @app.post("/api/files/{session_id}/content")
    async def write(session_id: str, path: str, request: Request, overwrite: bool = False):
        session = get_session(session_id)
        wanted = Path(path)
        name = wanted.name
        if not name or name.startswith(".") or "\x00" in name or "\\" in name:
            raise HTTPException(status_code=400, detail="Give a file name that does not start with a dot.")
        folder = resolve(session, str(wanted.parent), require_directory=True)
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > limit:
                raise HTTPException(status_code=413, detail="The file is too large.")
        saved = await run_in_threadpool(_write, folder, name, bytes(data), overwrite)
        return described(saved, resolve(session, "", require_directory=True))
