"""
Builds the animated 12-second reel.

Pillow draws every frame and pipes the raw pictures to ffmpeg. Timeline:
0-4 s first line of dialogue, 4-8 s the reply, 8-12 s poster and movie title.
"""

import colorsys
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
def accent_colour(img):
    """A bright colour taken from the poster, used for the speakers' names."""
    best, score = (255, 214, 102), 0.15
    for count, (r, g, b) in img.convert("RGB").resize((60, 90)).quantize(8).convert("RGB").getcolors(5400):
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s * v * (count / 5400) ** 0.3 > score:
            score = s * v * (count / 5400) ** 0.3
            best = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(h, min(s, 0.6), 1.0))
    return best


def word_layer(word, size, fill=(255, 255, 255)):
    """One word on a fixed-height strip, so that all words share the same baseline."""
    font = load_font(size)
    img = Image.new("RGBA", (int(font.getlength(word)) + 8, int(size * 1.4)), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((4, 2), word, font=font, fill=fill + (255,), stroke_width=3, stroke_fill=(0, 0, 0, 255))
    return Layer(img)


def subtitle(line, colour):
    """Layers and positions for one line of dialogue. Longer lines get a smaller font."""
    size, rows = fit_lines(line["text"].strip(), (46, 42, 38, 34), 3)
    gap = round(size * 1.3)
    top = 1020 - gap * len(rows)                  # above Instagram's bottom bar
    words = []
    for n, row in enumerate(rows):
        x = (W - load_font(size).getlength(row)) / 2
        for word in row.split():
            words.append((word_layer(word, size), x - 4, top + n * gap))
            x += load_font(size).getlength(word + " ")
    name = line.get("character", "").strip().upper()
    who = word_layer(name, 28, colour) if name else None
    return words, who, top - 48


def render_reel(out_path, *, title, year, lines, backdrops, poster, logo=None, ffmpeg="ffmpeg"):
    """0-4 s first line, 4-8 s the reply, 8-12 s the movie's poster and title."""
    pics = list(backdrops) or ([poster] if poster else [])
    if not pics:
        raise RenderError("There were no images to build the reel from.")
    end_pic = poster or pics[0]
    covers = [make_cover(pics[0], 0.9), make_cover(pics[1] if len(pics) > 1 else pics[0], 0.8),
              make_cover(end_pic, 0.35, blur=14)]
    colour = accent_colour(end_pic)
    talk = [subtitle(line, colour) for line in lines[:2]]
    card = poster_layer(poster, width=400) if poster else None
    if logo:
        logo = logo.copy()
        logo.thumbnail((500, 190), Image.LANCZOS)
        names = [Layer(logo)]
    else:
        size, rows = fit_lines(title, (56, 48, 40, 34), 2)
        names = [text_layer(row, size) for row in rows]
    names.append(text_layer(str(year), 30, fill=colour, stroke=2))
    black = Image.new("RGB", (W, H))

    def scene(i, t):
        k = clamp((t - 4 * i) / 4.4)
        zoom, pan = [(1.0 + 0.12 * k, 0), (1.1, -0.7 + 1.4 * k), (1.0 + 0.06 * k, 0)][i]
        frame = zoom_frame(covers[i], zoom, pan)
        if i < 2:
            words, who, who_y = talk[i]
            start = 4 * i + 0.5
            step = min(0.22, 2.2 / max(1, len(words)))           # all words appear within 2.2 s
            if who:
                who.paste_on(frame, (W - who.size[0]) // 2, who_y, ramp(t, start - 0.3, start))
            for n, (layer, x, y) in enumerate(words):
                layer.paste_on(frame, x, y, ramp(t, start + n * step, start + n * step + 0.2))
        else:
            p = ramp(t, 8.2, 9.0)
            y = 170
            if card:
                card.paste_on(frame, (W - card.size[0]) // 2, y + 20 * (1 - p), p)
                y += card.size[1] + 40
            else:
                y = 500
            for layer in names:
                layer.paste_on(frame, (W - layer.size[0]) // 2, y, ramp(t, 8.8, 9.4))
                y += layer.size[1] + 14
        return frame

    def draw_frame(t):
        i = min(2, int(t // 4))
        frame = scene(i, t)
        if i and t - 4 * i < 0.4:                                 # crossfade from the previous part
            frame = Image.blend(scene(i - 1, t), frame, ramp(t, 4 * i, 4 * i + 0.4))
        start = ramp(t, 0.0, 0.4)
        return frame if start >= 1 else Image.blend(black, frame, start)

    _encode(out_path, draw_frame, ffmpeg)
    if Path(out_path).stat().st_size > MAX_BYTES:                 # too big to send back: squeeze it harder
        smaller = str(out_path) + ".small.mp4"
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(out_path), "-an", "-c:v", "libx264",
               "-preset", "veryfast", "-b:v", "800k", "-pix_fmt", "yuv420p", "-movflags", "+faststart", smaller]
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
           "-af", f"volume='if(lt(t,4),0.75,1)':eval=frame,afade=t=in:st=0:d=0.6,afade=t=out:st={DURATION - 1.5}:d=1.5",
           "-t", str(DURATION), "-movflags", "+faststart", out]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        raise RenderError(result.stderr[-300:].decode(errors="replace"))
    Path(out).replace(video_path)

