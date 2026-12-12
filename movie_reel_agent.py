"""
Movie-quote Reel agent (free version, no AI API needed)
Flow: next unused quote from quotes.json -> images (TMDB) -> video (ffmpeg)
      -> YOU approve -> post (Instagram Graph API)

Setup:
  pip install requests pillow cloudinary
  Install ffmpeg and make sure `ffmpeg` works in your terminal.
  Put royalty-free .mp3 files in a folder called ./music
  Put quotes.json in the same folder as this script.

Environment variables:
  TMDB_API_KEY        free at themoviedb.org
  CLOUDINARY_URL      from your Cloudinary dashboard (cloudinary://...)
  IG_ACCESS_TOKEN     token from your Meta app dashboard (needed only to post)
  IG_USER_ID          your Instagram account's numeric ID (needed only to post)
"""

import json
import os
import random
import subprocess
import time
import urllib.parse
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

OUT = Path("output")
OUT.mkdir(exist_ok=True)
MUSIC_DIR = Path("music")
QUOTES_FILE = Path("quotes.json")
W, H = 1080, 1920
DURATION = 12  # seconds

COMMON_TAGS = ["#movies", "#moviequotes", "#genz", "#relatable"]


# ---------------------------------------------------------------- 1. QUOTES
def load_quotes():
    if not QUOTES_FILE.exists():
        raise SystemExit("quotes.json not found. Put it in the same folder as this script.")
    return json.loads(QUOTES_FILE.read_text(encoding="utf-8"))


def save_quotes(quotes):
    QUOTES_FILE.write_text(json.dumps(quotes, indent=2, ensure_ascii=False), encoding="utf-8")


def next_quote(quotes):
    for q in quotes:
        if not q.get("used"):
            return q
    raise SystemExit("No unused quotes left. Ask Claude for a new batch!")


def verify_link(q):
    query = f'"{q["quote"]}" {q["movie"]} quote'
    return "https://www.google.com/search?q=" + urllib.parse.quote(query)


# ---------------------------------------------------------------- 2. IMAGES
def fetch_tmdb_images(title, year):
    key = os.environ["TMDB_API_KEY"]
    r = requests.get(
        "https://api.themoviedb.org/3/search/movie",
        params={"api_key": key, "query": title, "year": year},
        timeout=20,
    )
    r.raise_for_status()
    results = r.json().get("results")
    if not results:
        raise RuntimeError(f"No TMDB result for {title} ({year})")
    movie = results[0]
    base = "https://image.tmdb.org/t/p/original"

    poster = Image.open(BytesIO(requests.get(base + movie["poster_path"], timeout=30).content)).convert("RGB")
    backdrop = None
    if movie.get("backdrop_path"):
        backdrop = Image.open(BytesIO(requests.get(base + movie["backdrop_path"], timeout=30).content)).convert("RGB")
    return poster, backdrop


# ---------------------------------------------------------------- 3. VIDEO
def cover_fit(img, w, h):
    scale = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * scale), int(img.height * scale)))
    left = (img.width - w) // 2
    top = (img.height - h) // 2
    return img.crop((left, top, left + w, top + h))


def wrap(draw, text, font, max_width):
    words, lines, line = text.split(), [], ""
    for word in words:
        test = f"{line} {word}".strip()
        if draw.textlength(test, font=font) <= max_width:
            line = test
        else:
            lines.append(line)
            line = word
    lines.append(line)
    return lines


def get_font(size):
    for path in [
        "C:/Windows/Fonts/arialbd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_frame(q, poster, backdrop):
    bg_source = backdrop or poster
    bg = cover_fit(bg_source, W, H).filter(ImageFilter.GaussianBlur(12))
    bg = ImageEnhance.Brightness(bg).enhance(0.45)

    p_h = 900
    p_w = int(poster.width * p_h / poster.height)
    p = poster.resize((p_w, p_h))
    bg.paste(p, ((W - p_w) // 2, 140))

    draw = ImageDraw.Draw(bg)
    quote_font = get_font(54)
    small_font = get_font(36)

    text = f"\u201c{q['quote']}\u201d"
    lines = wrap(draw, text, quote_font, W - 160)
    y = 1110
    for line in lines:
        w = draw.textlength(line, font=quote_font)
        draw.text(((W - w) / 2, y), line, font=quote_font, fill="white",
                  stroke_width=2, stroke_fill="black")
        y += 70

    credit = f"{q['character']}  \u2022  {q['movie']} ({q['year']})"
    w = draw.textlength(credit, font=small_font)
    draw.text(((W - w) / 2, y + 30), credit, font=small_font, fill="#dddddd")

    frame_path = OUT / "frame.png"
    bg.save(frame_path)
    poster.save(OUT / "cover.jpg", quality=92)
    return frame_path


# Which of YOUR music folders suit each quote mood. A track is picked at random
# from all the folders listed. Edit this to match your folder names.
MOOD_FOLDERS = {
    "sad": ["sad"],
    "heartbreak": ["sad", "hope"],
    "funny": ["rock"],
    "relatable": ["hope", "mystery"],
}
AUDIO_EXTS = (".mp3", ".m4a", ".wav", ".ogg", ".flac")


def tracks_in(folder):
    if not folder.exists():
        return []
    return [p for p in folder.iterdir() if p.suffix.lower() in AUDIO_EXTS]


def pick_track(mood, folder=None):
    """Random track from the folders that match the mood (or a quote's own
    "music_folder" override). Falls back to music/ itself, then to any folder."""
    names = [folder] if folder else MOOD_FOLDERS.get(mood, [])
    pool = [t for n in names for t in tracks_in(MUSIC_DIR / n)]
    if not pool:
        pool = tracks_in(MUSIC_DIR)
    if not pool and MUSIC_DIR.exists():
        pool = [p for p in MUSIC_DIR.rglob("*") if p.suffix.lower() in AUDIO_EXTS]
    return random.choice(pool) if pool else None


# ---------------------------------------------------------------- MUSIC (Openverse API)
# Openverse is a free search engine for openly licensed media. It needs NO account and NO key.
# Its audio comes from Jamendo, Freesound and Wikimedia Commons, and every result includes the
# license and a ready-made credit line, which we put in your caption.
#
# For a personal, non-commercial page we accept: CC0, public domain, CC BY, CC BY-NC.
# ND (no derivatives) and SA (share-alike) are skipped on purpose, because mixing a song into a
# video is generally treated as adapting it. Edit the set below if you know better.
OPENVERSE_URL = "https://api.openverse.org/v1/audio/"
ALLOWED_LICENSES = {"cc0", "pdm", "by", "by-nc"}
MUSIC_LOG = OUT / "used_music.json"      # remembers tracks already used, so they don't repeat

# Search words for each mood (or for each of your music folder names). Several are tried in
# random order, so every reel gets a different track.
MOOD_QUERIES = {
    "sad": ["sad piano", "emotional piano", "melancholic", "sad ambient"],
    "heartbreak": ["romantic piano", "emotional", "nostalgic", "sad guitar"],
    "funny": ["funny", "playful", "happy upbeat", "quirky"],
    "relatable": ["chillout", "lofi", "ambient", "dreamy"],
    "hope": ["uplifting", "inspirational", "hopeful piano", "cinematic"],
    "mystery": ["mysterious", "dark ambient", "cinematic", "suspense"],
    "rock": ["rock", "energetic guitar", "indie rock"],
}


def load_used_music():
    try:
        return set(json.loads(MUSIC_LOG.read_text()))
    except Exception:
        return set()


def remember_music(track_id):
    used = load_used_music()
    used.add(str(track_id))
    MUSIC_LOG.write_text(json.dumps(sorted(used)))


def duration_seconds(item):
    """Openverse may report length in milliseconds; handle both."""
    d = item.get("duration") or 0
    return d / 1000 if d > 3000 else d


def openverse_music(key):
    """Search Openverse for a track that matches the mood. Returns a dict or None."""
    used = load_used_music()
    queries = MOOD_QUERIES.get(key, MOOD_QUERIES["relatable"])[:]
    random.shuffle(queries)
    headers = {"User-Agent": "ReelQuoteStudio/1.0 (personal project)"}

    for query in queries:
        for source in ("jamendo", None):        # Jamendo first (best music), then any source
            params = {"q": query, "category": "music", "page_size": 20,
                      "license": ",".join(sorted(ALLOWED_LICENSES))}
            if source:
                params["source"] = source
            results = []
            for page in (random.randint(1, 3), 1):      # a random page for variety, then page 1
                try:
                    r = requests.get(OPENVERSE_URL, params={**params, "page": page},
                                     headers=headers, timeout=30)
                    r.raise_for_status()
                    results = r.json().get("results", [])
                except Exception as e:
                    print(f"Openverse search failed: {e}")
                    return None
                if results:
                    break

            ok = [t for t in results
                  if (t.get("license") or "").lower() in ALLOWED_LICENSES
                  and t.get("url")
                  and duration_seconds(t) >= 25
                  and str(t.get("id")) not in used]
            if not ok:
                continue

            # Prefer instrumentals, because singing competes with the quote text
            def is_instrumental(t):
                tags = " ".join(str(x).lower() for x in (t.get("tags") or []))
                return "instrumental" in tags or "instrumental" in (t.get("title") or "").lower()
            instrumental = [t for t in ok if is_instrumental(t)]
            t = random.choice(instrumental or ok)

            try:
                audio = requests.get(t["url"], headers=headers, timeout=90)
                audio.raise_for_status()
                if len(audio.content) < 50_000:
                    raise ValueError("file too small to be a song")
            except Exception as e:
                print(f"Could not download '{t.get('title')}': {e}")
                continue
            path = OUT / "music.mp3"
            path.write_bytes(audio.content)

            lic = (t.get("license") or "").upper()
            lic_name = {"CC0": "CC0", "PDM": "Public Domain"}.get(
                lic, f"CC {lic} {t.get('license_version') or ''}".strip())
            credit = t.get("attribution") or (
                f'"{t.get("title")}" by {t.get("creator")} ({lic_name}).')
            link = t.get("foreign_landing_url") or t.get("license_url") or ""
            return {"path": path, "credit": f"Music: {credit} {link}".strip(),
                    "id": t["id"], "start": 10 if duration_seconds(t) >= 40 else 0}
    print("No suitable Openverse track found for this mood.")
    return None


def get_music(mood, folder=None):
    """Openverse API first; your local music folders (if you still have them) as a backup."""
    music = openverse_music(folder or mood)
    if music:
        return music
    track = pick_track(mood, folder)
    return {"path": track, "credit": None, "id": None, "start": 0}


def build_video(frame_path, track=None, start=0):
    video_path = OUT / "reel.mp4"
    if track:
        print(f"Using music: {track.name} (starting at {start}s)")
    else:
        print("No music found, making a silent reel.")

    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(frame_path)]
    if track:
        cmd += ["-stream_loop", "-1", "-ss", str(start), "-i", str(track)]
    cmd += [
        "-t", str(DURATION),
        "-vf", "scale=1080:1920,format=yuv420p",
        "-c:v", "libx264", "-r", "30",
    ]
    if track:
        cmd += ["-c:a", "aac", "-b:a", "192k",
                "-af", f"afade=t=in:st=0:d=0.5,afade=t=out:st={DURATION-1}:d=1"]
    cmd += [str(video_path)]
    subprocess.run(cmd, check=True)
    return video_path


# ---------------------------------------------------------------- 4. HOSTING
def upload_public(path, resource_type="video"):
    import cloudinary.uploader
    res = cloudinary.uploader.upload(str(path), resource_type=resource_type)
    return res["secure_url"]


# ---------------------------------------------------------------- 5. POST
# Your Meta app uses "Unified login", which hands out Facebook-style tokens, so the default
# host is graph.facebook.com. If you ever get an Instagram-login token instead, set
# IG_HOST to https://graph.instagram.com
IG_HOST = os.environ.get("IG_HOST", "https://graph.facebook.com")
IG_API_VERSION = os.environ.get("IG_API_VERSION", "v25.0")   # newer/older version if Meta complains


def ig_headers():
    return {"Authorization": f"Bearer {os.environ['IG_ACCESS_TOKEN']}"}


def ig_user_id():
    """Your Instagram account's numeric ID (IG_USER_ID). With an Instagram-login token
    it can be found automatically from the token."""
    uid = os.environ.get("IG_USER_ID")
    if uid:
        return uid
    if "graph.instagram.com" in IG_HOST:
        r = requests.get(f"{IG_HOST}/{IG_API_VERSION}/me", params={"fields": "user_id,username"},
                         headers=ig_headers(), timeout=30)
        r.raise_for_status()
        info = r.json()
        print(f"Posting as @{info.get('username')}")
        return info.get("user_id") or info["id"]
    raise SystemExit("Set IG_USER_ID to your Instagram account's numeric ID "
                     "(setx IG_USER_ID \"123456789\"), then open a new Command Prompt.")


def post_reel(video_url, cover_url, caption):
    base = f"{IG_HOST}/{IG_API_VERSION}/{ig_user_id()}"

    r = requests.post(f"{base}/media", headers=ig_headers(), data={
        "media_type": "REELS",
        "video_url": video_url,
        "cover_url": cover_url,
        "caption": caption,
    }, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram rejected the upload: {r.text}")
    container_id = r.json()["id"]

    for _ in range(40):   # wait up to ~6 minutes for Instagram to process the video
        s = requests.get(f"{IG_HOST}/{IG_API_VERSION}/{container_id}",
                         params={"fields": "status_code"}, headers=ig_headers(), timeout=30).json()
        status = s.get("status_code")
        print("Instagram status:", status)
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {s}")
        time.sleep(10)

    r = requests.post(f"{base}/media_publish", headers=ig_headers(),
                      data={"creation_id": container_id}, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram refused to publish: {r.text}")
    return r.json()


# ---------------------------------------------------------------- MAIN
def main():
    quotes = load_quotes()
    q = next_quote(quotes)

    print("\n=== NEXT QUOTE ===")
    print(f"\"{q['quote']}\"")
    print(f"{q['character']} - {q['movie']} ({q['year']})")
    print(f"Mood: {q.get('mood', '-')}   Confidence: {q.get('confidence', '-')}")
    print(f"VERIFY THE QUOTE HERE: {verify_link(q)}\n")

    print("Fetching images...")
    poster, backdrop = fetch_tmdb_images(q["movie"], q["year"])

    print("Building reel (this can take a minute on an older laptop)...")
    frame = build_frame(q, poster, backdrop)
    music = get_music(q.get("mood"), q.get("music_folder"))
    video = build_video(frame, music["path"], music["start"])

    tags = list(dict.fromkeys(q.get("hashtags", []) + COMMON_TAGS))
    credit_block = f"\n\n{music['credit']}" if music["credit"] else ""
    caption = (q["caption"] + "\n\n" + " ".join(tags) + credit_block
               + "\n\nPosters via TMDB. This account uses the TMDB API but is not endorsed or certified by TMDB.")
    print("\n=== DRAFT ===")
    print(f"Video saved at: {video}")
    print(f"Caption:\n{caption}\n")

    choice = input("p = post to Instagram | s = skip this quote | n = quit for now: ").strip().lower()
    if choice == "s":
        q["used"] = True
        q["skipped"] = True
        save_quotes(quotes)
        print("Skipped. It won't be used again.")
        return
    if choice != "p":
        print("Nothing posted. This quote stays in the queue.")
        return

    print("Uploading files...")
    video_url = upload_public(video, "video")
    cover_url = upload_public(OUT / "cover.jpg", "image")

    print("Posting to Instagram...")
    result = post_reel(video_url, cover_url, caption)
    print("Posted!", result)

    q["used"] = True
    save_quotes(quotes)
    if music["id"]:
        remember_music(music["id"])


if __name__ == "__main__":
    main()
