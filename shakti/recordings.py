"""Private local recordings stored separately from CRM and transcript JSON."""
import hashlib
import os
import re
import tempfile
from pathlib import Path
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse

MAX_BYTES=20*1024*1024

def recording_path(base, call_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", call_id):
        raise HTTPException(404,"Recording not found")
    return Path(base)/"recordings"/(call_id+".audio")

def format_of(header):
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm","webm"
    if header.startswith(b"OggS"):
        return "audio/ogg","ogg"
    if len(header)>=8 and header[4:8]==b"ftyp":
        return "audio/mp4","m4a"
    raise HTTPException(415,"Unsupported recording format")

def recording_info(base,call_id):
    path=recording_path(base,call_id)
    if not path.is_file():
        return {"available":False}
    with path.open("rb") as f:
        mime, ext=format_of(f.read(16))
    return {"available":True,"mime_type":mime,"extension":ext,"size_bytes":path.stat().st_size}

def download_recording(base,call_id,inline=False):
    path=recording_path(base,call_id)
    info=recording_info(base,call_id)
    if not info["available"]:
        raise HTTPException(404,"Recording not found")
    return FileResponse(path, media_type=info["mime_type"],
                        filename=f"Shakti-{call_id}.{info['extension']}",
                        content_disposition_type="inline" if inline else "attachment",
                        headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})

async def save_recording(base,call_id,request:Request,call_exists):
    path=recording_path(base,call_id)
    if not call_exists:
        raise HTTPException(404,"Call record not saved yet")
    content_type=request.headers.get("content-type","").split(";",1)[0].strip().lower()
    if content_type not in ("audio/webm","audio/ogg","audio/mp4"):
        raise HTTPException(415,"Upload must be an audio recording")
    try:
        declared=int(request.headers.get("content-length","0"))
    except ValueError:
        raise HTTPException(400,"Invalid Content-Length")
    if declared>MAX_BYTES:
        raise HTTPException(413,"Recording is too large")
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(dir=path.parent,prefix=".pending-",suffix=".tmp")
    total=0; digest=hashlib.sha256(); header=bytearray()
    try:
        with os.fdopen(fd,"wb") as f:
            async for chunk in request.stream():
                total+=len(chunk)
                if total>MAX_BYTES:
                    raise HTTPException(413,"Recording is too large")
                if len(header)<16:
                    header.extend(chunk[:16-len(header)])
                digest.update(chunk);f.write(chunk)
        if not total:
            raise HTTPException(400,"Recording is empty")
        mime,_=format_of(bytes(header))
        if mime!=content_type:
            raise HTTPException(415,"Recording container does not match declared type")
        try:
            os.link(temp,path) # atomic create, never overwrite a different recording
        except FileExistsError:
            if path.stat().st_size!=total:
                raise HTTPException(409,"A different recording already exists")
            existing=hashlib.sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda:f.read(65536),b""):
                    existing.update(chunk)
            if existing.digest()!=digest.digest():
                raise HTTPException(409,"A different recording already exists")
        return recording_info(base,call_id)
    finally:
        os.unlink(temp)
