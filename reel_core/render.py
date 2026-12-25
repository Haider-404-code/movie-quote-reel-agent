"""
Builds the animated 12-second reel.

Pillow draws every frame (zoom, crossfade, fading text) and pipes the raw pictures to ffmpeg,
which turns them into an MP4. Timeline:

   0 - 4.5 s   Scene A: a scene from the movie, slowly zooming, with the hook line
   4 - 5 s     crossfade into Scene B (a darker, blurred scene)
   5 - 12 s    poster appears, then the quote fades in line by line, then the character and title
"""

import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

W, H, FPS, DURATION = 720, 1280, 24, 12
HEADROOM = 1.15            # scenes are prepared 15% larger than the frame so they can zoom in
TEXT_WIDTH = 600
FONT_DIR = Path(__file__).parent / "fonts"
MAX_BYTES = 3_800_000      # Vercel refuses responses over 4.5 MB, so stay comfortably under


class RenderError(Exception):
    """The video could not be built."""


# ------------------------------------------------------------------ small helpers
def clamp(x):
    return max(0.0, min(1.0, x))


def ease(x):
    """Smooth start and end (0 to 1)."""
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ramp(t, start, end):
    """0 before `start`, 1 after `end`, smooth in between."""
    return ease((t - start) / (end - start))


_font_cache = {}


def _open_font(path, size):
    font = ImageFont.truetype(str(path), size)
    if "Variable" in path.name:
        try:
            font.set_variation_by_axes([700])      # Montserrat comes as one file; 700 means bold
        except Exception:
            pass
    return font


def load_font(size):
    """Montserrat Bold if available, otherwise DejaVu Bold, otherwise whatever Pillow has."""
    if size in _font_cache:
        return _font_cache[size]
    font = None
    for path in [FONT_DIR / "Montserrat-Variable.ttf", FONT_DIR / "DejaVuSans-Bold.ttf",
                 Path("C:/Windows/Fonts/arialbd.ttf"),
                 Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]:
        try:
            font = _open_font(path, size)
            break
        except OSError:
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size=size)
        except TypeError:
            font = ImageFont.load_default()
    _font_cache[size] = font
    return font


def wrap(text, font, max_width):
    lines, line = [], ""
    for word in text.split():
        test = f"{line} {word}".strip()
        if font.getlength(test) <= max_width or not line:
            line = test
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


class Layer:
    """A small picture of text (or a poster) that can be pasted with any opacity."""

    def __init__(self, img):
        img = img.convert("RGBA")
        self.size = img.size
        self.rgb = img.convert("RGB")
        self.alpha = img.getchannel("A")

    def paste_on(self, frame, x, y, opacity):
        if opacity <= 0.003:
            return
        mask = self.alpha if opacity >= 0.995 else self.alpha.point(lambda p, o=opacity: int(p * o))
        frame.paste(self.rgb, (int(x), int(y)), mask)


def text_layer(text, size, fill=(255, 255, 255), stroke=3):
    font = load_font(size)
    left, top, right, bottom = font.getbbox(text, stroke_width=stroke)
    pad = 4
    img = Image.new("RGBA", (right - left + 2 * pad, bottom - top + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((pad - left, pad - top), text, font=font, fill=fill + (255,),
                             stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
    return Layer(img)


def fit_lines(text, sizes, max_lines):
    """The biggest font size at which the text fits in max_lines lines."""
    for size in sizes:
        lines = wrap(text, load_font(size), TEXT_WIDTH)
        if len(lines) <= max_lines:
            return size, lines
    return sizes[-1], wrap(text, load_font(sizes[-1]), TEXT_WIDTH)


def poster_layer(poster, width=230, radius=16):
    height = round(poster.height * width / poster.width)
    img = poster.convert("RGB").resize((width, height), Image.LANCZOS).convert("RGBA")
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius, fill=255)
    img.putalpha(mask)
    return Layer(img)


# ------------------------------------------------------------------ scenes
def make_cover(img, brightness, blur=0, top_shade=0.35, bottom_shade=0.7):
    """Scale and crop a picture to fill the frame (plus zoom room), then darken and shade it."""
    pw, ph = round(W * HEADROOM), round(H * HEADROOM)
    scale = max(pw / img.width, ph / img.height)
    resized = img.convert("RGB").resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    left, top = (resized.width - pw) // 2, (resized.height - ph) // 2
    cover = resized.crop((left, top, left + pw, top + ph))
    if blur:
        cover = cover.filter(ImageFilter.GaussianBlur(blur))
    cover = ImageEnhance.Brightness(cover).enhance(brightness)
    # Dark gradients at the top and bottom keep the text readable
    grad = Image.linear_gradient("L").resize((pw, ph))                        # black top, white bottom
    bottom = grad.point(lambda p: int((p / 255) ** 2 * 255 * bottom_shade))
    top_g = grad.transpose(Image.FLIP_TOP_BOTTOM).point(lambda p: int((p / 255) ** 3 * 255 * top_shade))
    shade = ImageChops.lighter(bottom, top_g)
    return Image.composite(Image.new("RGB", (pw, ph), (0, 0, 0)), cover, shade)


def zoom_frame(cover, zoom, pan):
    """A W x H view of the cover. zoom 1.0 shows all of it; higher zooms in. pan shifts sideways."""
    pw, ph = cover.size
    ww, wh = pw / zoom, ph / zoom
    x0 = (pw - ww) / 2 * (1 + pan)
    x0 = min(max(x0, 0), pw - ww)
    y0 = (ph - wh) / 2
    return cover.transform((W, H), Image.AFFINE, (ww / W, 0, x0, 0, wh / H, y0), resample=Image.BILINEAR)


# ------------------------------------------------------------------ the reel
def render_reel(out_path, *, title, year, quote, character, hook, backdrops, poster, ffmpeg="ffmpeg"):
    """Draw every frame and encode the MP4. backdrops: list of Pillow images; poster: image or None."""
    pics = list(backdrops) or ([poster] if poster else [])
    if not pics:
        raise RenderError("There were no images to build the reel from.")
    cover_a = make_cover(pics[0], brightness=0.85)
    cover_b = make_cover(pics[1] if len(pics) > 1 else pics[0], brightness=0.42, blur=7,
                         top_shade=0.2, bottom_shade=0.3)

    # ---- Scene A text
    hook_text = (hook or "").strip()          # empty means you chose no hook line
    size, lines = fit_lines(hook_text, (60, 54, 48, 42, 36), 4) if hook_text else (60, [])
    hook_layers = [text_layer(line, size) for line in lines]
    hook_gap = round(size * 1.3)
    hook_top = 470 - (len(hook_layers) * hook_gap) // 2
    label_a = text_layer(f"{title}  \u2022  {year}", 30, fill=(225, 225, 235), stroke=2)
    label_y = hook_top + len(hook_layers) * hook_gap + 28     # just under the hook, clear of Instagram's bottom bar

    # ---- Scene B text
    q_size, q_lines = fit_lines(f"\u201c{quote.strip()}\u201d", (56, 50, 44, 38, 34), 6)
    q_layers = [text_layer(line, q_size) for line in q_lines]
    q_gap = round(q_size * 1.3)
    poster_l = poster_layer(poster) if poster else None
    q_top = 500 if poster_l else max(300, (H - len(q_layers) * q_gap) // 2 - 60)
    who_layer = text_layer(f"\u2014 {character}" if character else "", 34, fill=(190, 185, 255), stroke=2) if character else None
    movie_layer = text_layer(f"{title} ({year})", 28, fill=(215, 215, 225), stroke=2)
    q_end = q_top + len(q_layers) * q_gap
    last_line_start = 5.3 + 0.45 * (len(q_layers) - 1)

    black = Image.new("RGB", (W, H), (0, 0, 0))

    def draw_frame(t):
        # --- backgrounds with a slow zoom, then a crossfade A -> B
        b_amount = ramp(t, 4.0, 5.0)
        a = zoom_frame(cover_a, 1.0 + 0.10 * clamp(t / 5.0), -0.3 + 0.6 * clamp(t / 5.0)) if b_amount < 1 else None
        k = clamp((t - 4.0) / 8.0)
        b = zoom_frame(cover_b, 1.0 + 0.08 * k, 0.3 - 0.6 * k) if b_amount > 0 else None
        frame = a if b_amount <= 0 else b if b_amount >= 1 else Image.blend(a, b, b_amount)

        # --- Scene A text: hook, then the movie's name
        out_a = 1 - ramp(t, 3.7, 4.3)
        if out_a > 0:
            fade_in = ramp(t, 0.4, 1.0)
            for i, layer in enumerate(hook_layers):
                layer.paste_on(frame, (W - layer.size[0]) // 2, hook_top + i * hook_gap + 14 * (1 - fade_in),
                               fade_in * out_a)
            label_a.paste_on(frame, (W - label_a.size[0]) // 2, label_y, ramp(t, 1.0, 1.6) * out_a)

        # --- Scene B text: poster, quote line by line, character, movie
        if poster_l:
            p = ramp(t, 4.8, 5.6)
            poster_l.paste_on(frame, (W - poster_l.size[0]) // 2, 110 - 20 * (1 - p), p)
        for i, layer in enumerate(q_layers):
            p = ramp(t, 5.3 + 0.45 * i, 5.8 + 0.45 * i)
            layer.paste_on(frame, (W - layer.size[0]) // 2, q_top + i * q_gap + 14 * (1 - p), p)
        if who_layer:
            p = ramp(t, last_line_start + 0.7, last_line_start + 1.2)
            who_layer.paste_on(frame, (W - who_layer.size[0]) // 2, q_end + 24 + 10 * (1 - p), p)
        p = ramp(t, last_line_start + 1.2, last_line_start + 1.7)
        movie_layer.paste_on(frame, (W - movie_layer.size[0]) // 2, q_end + 24 + (50 if who_layer else 0) + 10 * (1 - p), p)

        # --- short fade in from black at the very start
        start = ramp(t, 0.0, 0.4)
        return frame if start >= 1 else Image.blend(black, frame, start)

    _encode(out_path, draw_frame, ffmpeg)

    size_bytes = Path(out_path).stat().st_size
    if size_bytes > MAX_BYTES:                       # too big to send back: squeeze it harder
        smaller = str(out_path) + ".small.mp4"
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(out_path), "-an", "-c:v", "libx264",
               "-preset", "veryfast", "-b:v", "800k", "-maxrate", "1000k", "-bufsize", "2000k",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", smaller]
        if subprocess.run(cmd, capture_output=True).returncode == 0:
            Path(smaller).replace(out_path)


def _encode(out_path, draw_frame, ffmpeg):
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-b:v", "1500k", "-maxrate", "1800k", "-bufsize", "3000k",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path),
    ]
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
        try:
            for i in range(FPS * DURATION):
                proc.stdin.write(draw_frame(i / FPS).tobytes())
        except BrokenPipeError:
            pass                                      # ffmpeg stopped early; its error is read below
        finally:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
        code = proc.wait()
        if code != 0:
            err.seek(0)
            raise RenderError(err.read()[-300:].decode(errors="replace"))


def add_music(video_path, audio_path, ffmpeg="ffmpeg", start=0):
    """Mix a song into an existing reel. The picture is copied as is, so this is quick."""
    out = str(video_path) + ".music.mp4"
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(video_path),
           "-stream_loop", "-1", "-ss", str(start), "-i", str(audio_path),     # loop short songs
           "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
           "-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={DURATION - 1.5}:d=1.5",
           "-t", str(DURATION), "-movflags", "+faststart", out]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        raise RenderError(result.stderr[-300:].decode(errors="replace"))
    Path(out).replace(video_path)

