"""
Reel Quote Studio: web backend.
Step 9: movie lookup, verified quote suggestions, the animated reel, and background music.
Vercel looks for a FastAPI object named `app` in a file called app.py.
"""

import subprocess
import tempfile
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from typing import Optional

import imageio_ffmpeg
import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pydantic import BaseModel, Field

from reel_core import ai, music, quotes, render, tmdb
from reel_core.page import INDEX_HTML

app = FastAPI(title="Reel Quote Studio")

# imageio-ffmpeg ships its own ffmpeg program, so the server doesn't need ffmpeg installed.
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


@app.get("/", response_class=HTMLResponse)
def home():
    return INDEX_HTML


@app.get("/api/movie")
def movie(title: str = "", movie_id: Optional[int] = None):
    """Look up a movie by name: title, year, overview, poster and a few backdrops."""
    title = title.strip()
    if not title and not movie_id:
        raise HTTPException(status_code=400, detail="Please type a movie name.")
    try:
        return tmdb.lookup(title, movie_id=movie_id)
    except tmdb.MovieError as e:
        raise HTTPException(status_code=e.status, detail=str(e))


@app.get("/api/suggest")
def suggest_movies(title: str):
    """Movie names to choose from while the user types."""
    title = title.strip()[:100]
    if len(title) < 2:
        return []
    try:
        return tmdb.suggest_titles(title)
    except tmdb.MovieError as e:
        raise HTTPException(status_code=e.status, detail=str(e))


@app.get("/api/quotes")
def movie_quotes(title: str, year: Optional[str] = None, movie_id: Optional[int] = None,
                 style: str = "any"):
    """Suggest relatable quotes: the AI proposes, Wikiquote verifies, a second AI call reviews."""
    try:
        found = tmdb.lookup(title.strip(), year, movie_id)
        return quotes.suggest(found, style)
    except tmdb.MovieError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    except ai.AIError as e:
        raise HTTPException(status_code=503, detail=str(e))


class Line(BaseModel):
    text: str = Field(min_length=1, max_length=120)
    character: str = Field(default="", max_length=40)


class ReelRequest(BaseModel):
    movie_id: int
    lines: list[Line] = Field(min_length=2, max_length=2)     # the line and the reply
    mood: str = Field(default="relatable", max_length=20)
    music_terms: list[str] = Field(default_factory=list)
    strict_mood: bool = False          # True when you pick the mood yourself
    with_music: bool = True
    images: list[str] = Field(default_factory=list, max_length=2)   # pictures you picked


def download_image(url):
    r = requests.get(url, timeout=25)
    r.raise_for_status()
    return Image.open(BytesIO(r.content)).convert("RGB")


@app.get("/api/images")
def images(movie_id: int):
    """Posters and scenes the user can pick from."""
    try:
        return tmdb.all_images(movie_id)
    except tmdb.MovieError as e:
        raise HTTPException(status_code=e.status, detail=str(e))


@app.get("/api/cover")
def cover(movie_id: int, path: str):
    """One picture cropped to the vertical reel shape, as a download."""
    try:
        tmdb.check_paths(movie_id, [path])
        picture = tmdb.fetch_image(path, max_side=2600)
    except tmdb.MovieError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    out = BytesIO()
    ImageOps.fit(picture, (1080, 1920), Image.LANCZOS).save(out, "JPEG", quality=90)
    return Response(content=out.getvalue(), media_type="image/jpeg",
                    headers={"Content-Disposition": 'attachment; filename="reel-cover.jpg"'})


@app.post("/api/reel")
def make_reel(req: ReelRequest):
    """Build the animated 12-second reel for a chosen quote and return it as an MP4."""
    try:
        assets = tmdb.reel_assets(req.movie_id, req.images)
    except tmdb.MovieError as e:
        raise HTTPException(status_code=e.status, detail=str(e))

    urls = ([assets["poster"]] if assets["poster"] else []) + assets["backdrops"]
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:      # download the pictures at the same time
            images = list(pool.map(download_image, urls))
    except (requests.RequestException, OSError):
        raise HTTPException(status_code=502, detail="Could not download the movie images.")
    poster = images[0] if assets["poster"] else None
    backdrops = images[1:] if assets["poster"] else images

    with tempfile.TemporaryDirectory() as tmp:               # on Vercel only temporary storage is writable
        out = Path(tmp) / "reel.mp4"
        try:
            render.render_reel(out, title=assets["title"], year=assets["year"],
                               lines=[line.model_dump() for line in req.lines], backdrops=backdrops,
                               poster=poster, logo=tmdb.title_logo(req.movie_id), ffmpeg=FFMPEG)
        except render.RenderError as e:
            raise HTTPException(status_code=500, detail=f"Could not build the video: {e}")

        credit = None
        if req.with_music:
            track = music.find_track(req.mood, req.music_terms[:3], strict=req.strict_mood)   # None if nothing suitable turns up in time
            if track:
                audio = Path(tmp) / "song.audio"
                audio.write_bytes(track["audio"])
                try:
                    render.add_music(out, audio, ffmpeg=FFMPEG, start=track["start"])
                    credit = track["credit"]
                except render.RenderError:
                    credit = None                            # keep the silent reel rather than failing
        data = out.read_bytes()

    headers = {"Content-Disposition": 'inline; filename="reel.mp4"'}
    if credit:                                               # percent-encoded, because headers must be plain ASCII
        headers["X-Music-Credit"] = urllib.parse.quote(credit, safe="")
    elif req.with_music:
        headers["X-Music-Status"] = music.last_problem or "none_found"    # why the reel is silent
    return Response(content=data, media_type="video/mp4", headers=headers)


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
