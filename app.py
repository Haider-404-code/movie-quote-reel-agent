"""
Reel Quote Studio: web backend.
Step 5: movie lookup with TMDB and a first search page.
Vercel looks for a FastAPI object named `app` in a file called app.py.
"""

import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from PIL import Image, ImageDraw, ImageFont

from reel_core import tmdb
from reel_core.page import INDEX_HTML

app = FastAPI(title="Reel Quote Studio")

# imageio-ffmpeg ships its own ffmpeg program, so the server doesn't need ffmpeg installed.
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


@app.get("/", response_class=HTMLResponse)
def home():
    return INDEX_HTML


@app.get("/api/movie")
def movie(title: str):
    """Look up a movie by name: title, year, overview, poster and a few backdrops."""
    title = title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Please type a movie name.")
    try:
        return tmdb.lookup(title)
    except tmdb.MovieError as e:
        raise HTTPException(status_code=e.status, detail=str(e))


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/ffmpeg-info")
def ffmpeg_info():
    """Shows where ffmpeg lives and its version. Useful for debugging on Vercel later."""
    out = subprocess.run([FFMPEG, "-version"], capture_output=True, text=True)
    return {"path": FFMPEG, "version": out.stdout.splitlines()[0] if out.stdout else out.stderr}


def make_test_frame(path, w=720, h=1280):
    """A plain picture with some text, drawn with Pillow."""
    img = Image.new("RGB", (w, h), (25, 25, 60))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=64)
    except TypeError:                      # very old Pillow versions
        font = ImageFont.load_default()
    text = "ffmpeg works!"
    width = draw.textlength(text, font=font)
    draw.text(((w - width) / 2, h / 2 - 32), text, font=font, fill="white")
    img.save(path)


def render_test_video():
    """Makes a 5-second fade-in/fade-out video and returns its bytes.
    Files go in a temporary folder, because on Vercel only temporary storage is writable."""
    with tempfile.TemporaryDirectory() as tmp:
        frame = Path(tmp) / "frame.png"
        video = Path(tmp) / "test.mp4"
        make_test_frame(frame)
        cmd = [
            FFMPEG, "-y", "-loop", "1", "-i", str(frame),
            "-t", "5",
            "-vf", "format=yuv420p,fade=t=in:st=0:d=1,fade=t=out:st=4:d=1",
            "-r", "30", "-c:v", "libx264", "-preset", "ultrafast",
            "-movflags", "+faststart",
            str(video),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr[-500:])
        return video.read_bytes()


@app.get("/api/test-video")
def test_video():
    try:
        data = render_test_video()
    except Exception as e:
        return Response(content=f"ffmpeg failed: {e}", status_code=500, media_type="text/plain")
    return Response(content=data, media_type="video/mp4")
