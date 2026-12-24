"""Free background music with its credit line. No account and no key.

1. Wikimedia Commons: mostly piano, classical and ambient.
2. Openverse (https://openverse.org): the backup. It limits anonymous visitors more strictly.
"""

import array
import html
import random
import re
import subprocess
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg
import requests

OPENVERSE_URL = "https://api.openverse.org/v1/audio/"
COMMONS_URL = "https://commons.wikimedia.org/w/api.php"
# Wikimedia asks every program to say who it is and how to contact its owner.
HEADERS = {"User-Agent": "ReelQuoteStudio/1.0 (https://github.com/Haider-404-code/movie-quote-reel-agent)"}
AUDIO_TYPES = {"application/ogg", "audio/ogg", "audio/mpeg", "audio/flac", "audio/x-flac"}   # no MIDI

# A public website cannot know how visitors will use a reel (maybe on a business page), so only
# licenses that allow commercial use and changes are accepted: CC0, public domain, and CC BY (credit needed).
# NC (non-commercial), ND (no changes) and SA (share-alike) tracks are skipped on purpose.
ALLOWED_LICENSES = {"cc0", "pdm", "by"}

MAX_DOWNLOAD_BYTES = 3_000_000      # a reel only needs the first ~25 seconds of a song
MIN_SECONDS = 25
TIME_BUDGET = 20                    # seconds allowed per source; a silent reel beats a very slow one

# In Auto mode only soft moods are used. A mood you pick yourself is used exactly.
SOFT_MOODS = ("relatable", "heartbreak", "sad", "hope")
AUTO_MOOD = {"funny": "relatable", "mystery": "sad", "rock": "hope"}

COMMONS_QUERIES = {
    "sad": ["nocturne piano", "gymnopedie", "adagio piano"],
    "heartbreak": ["chopin nocturne", "liebestraum", "romantic piano"],
    "relatable": ["gymnopedie", "debussy piano", "ambient music"],
    "hope": ["pachelbel canon", "arabesque piano", "morning mood grieg"],
    "funny": ["ragtime piano", "scott joplin"],
    "mystery": ["gnossienne", "dark ambient"],
    "rock": ["rock instrumental"],
}

MOOD_QUERIES = {
    "sad": ["sad piano", "emotional piano", "melancholic", "sad ambient"],
    "heartbreak": ["romantic piano", "emotional", "nostalgic", "sad guitar"],
    "funny": ["funny", "playful", "happy upbeat", "quirky"],
    "relatable": ["chillout", "lofi", "ambient", "dreamy"],
    "hope": ["uplifting", "inspirational", "hopeful piano", "cinematic"],
    "mystery": ["mysterious", "dark ambient", "cinematic", "suspense"],
    "rock": ["rock", "energetic guitar", "indie rock"],
}


def duration_seconds(item):
    """Openverse may report length in milliseconds; handle both."""
    d = item.get("duration") or 0
    return d / 1000 if d > 3000 else d


def is_instrumental(item):
    tags = " ".join(str(t).lower() for t in (item.get("tags") or []))
    return "instrumental" in tags or "instrumental" in (item.get("title") or "").lower()


class RateLimited(Exception):
    """A music service said 'too many requests'."""


# Why the last search found nothing: "rate_limited", "none_found" or "error" (None if it worked).
# The website reads this to tell you what happened.
last_problem = None
_last_call = 0.0


def _wait_turn():
    """Openverse allows anonymous visitors roughly one request per second, so leave a gap."""
    global _last_call
    gap = time.monotonic() - _last_call
    if gap < 1.2:
        time.sleep(1.2 - gap)
    _last_call = time.monotonic()


def search(query):
    _wait_turn()
    r = requests.get(OPENVERSE_URL, headers=HEADERS, timeout=15, params={
        "q": query, "category": "music", "page_size": 20,
        "license": ",".join(sorted(ALLOWED_LICENSES)),
    })
    if r.status_code == 429:
        raise RateLimited()
    r.raise_for_status()
    results = r.json().get("results", [])
    return [t for t in results
            if (t.get("license") or "").lower() in ALLOWED_LICENSES
            and t.get("url") and duration_seconds(t) >= MIN_SECONDS]


def download_audio(url):
    """The first part of the song as bytes, or None if it doesn't look like audio."""
    with requests.get(url, headers=HEADERS, stream=True, timeout=(10, 20)) as r:
        r.raise_for_status()
        kind = (r.headers.get("Content-Type") or "").lower()
        if kind and not any(k in kind for k in ("audio", "mpeg", "ogg", "octet-stream")):
            return None
        data = bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data) >= MAX_DOWNLOAD_BYTES:
                break
    return bytes(data) if len(data) >= 50_000 else None


def credit_for(item):
    text = item.get("attribution")
    if not text:
        lic = (item.get("license") or "").upper()
        label = {"CC0": "CC0", "PDM": "Public Domain"}.get(lic, f"CC {lic} {item.get('license_version') or ''}".strip())
        text = f'"{item.get("title")}" by {item.get("creator")} ({label}).'
    link = item.get("foreign_landing_url") or item.get("license_url") or ""
    return f"Music: {text} {link}".strip()


def clean_terms(terms):
    """Phrases of plain words only, a few of them, because they go into a search query."""
    cleaned = []
    for t in (terms or []):
        t = " ".join("".join(ch for ch in str(t) if ch.isalpha() or ch == " ").lower().split())
        if 3 <= len(t) <= 30 and t not in cleaned:
            cleaned.append(t)
    return cleaned[:3]


def plain(value):
    """Commons details often contain HTML; keep only the text."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value or "")).split())


def commons_candidate(page):
    """One Commons result as a candidate, or None if we may not or cannot use it."""
    info = (page.get("imageinfo") or [{}])[0]
    meta = {k: v.get("value") for k, v in (info.get("extmetadata") or {}).items()}
    code = str(meta.get("License") or "").lower()
    free = code in ("cc0", "pd") or code.startswith("pd-")
    by = re.fullmatch(r"cc-by-\d\.\d(-[a-z]{2})?", code)          # rejects BY-SA, BY-NC, BY-ND
    length = info.get("duration") or 0
    if not (free or by) or meta.get("Restrictions"):
        return None
    if info.get("mime") not in AUDIO_TYPES or length < MIN_SECONDS or not info.get("url"):
        return None
    artist = plain(meta.get("Artist"))[:80]
    if by and not artist:
        return None                                                # CC BY requires a name
    title = plain(meta.get("ObjectName")) or page.get("title", "").removeprefix("File:").rsplit(".", 1)[0]
    label = plain(meta.get("LicenseShortName")) or ("Public domain" if free else code.upper())
    who = f" by {artist}" if artist else ""
    deed = f", {meta.get('LicenseUrl')}" if by and meta.get("LicenseUrl") else ""
    credit = f'Music: "{title[:90]}"{who} ({label}{deed}), trimmed. {info.get("descriptionurl", "")}'
    return {"url": info["url"], "credit": credit.strip(), "instrumental": True}


_commons_cache = {}


def commons_search(query):
    if query in _commons_cache:
        return _commons_cache[query]
    r = requests.get(COMMONS_URL, headers=HEADERS, timeout=10, params={
        "action": "query", "format": "json", "formatversion": 2,
        "generator": "search", "gsrsearch": f"filetype:audio {query}",
        "gsrnamespace": 6, "gsrlimit": 30,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
    })
    if r.status_code == 429:
        raise RateLimited()
    r.raise_for_status()
    pages = r.json().get("query", {}).get("pages", [])
    found = [c for c in map(commons_candidate, pages) if c]
    print(f"commons: '{query}' -> {len(pages)} results, {len(found)} usable")
    _commons_cache[query] = found
    return found


def find_start(audio):
    """Seconds to skip so the reel doesn't open on a quiet intro (measures loudness per second)."""
    rate = 8000
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "song"
            path.write_bytes(audio)
            pcm = subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "quiet", "-i", str(path),
                 "-t", "40", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                capture_output=True, timeout=20).stdout
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return 0
    samples = array.array("h", pcm[:len(pcm) // 2 * 2])
    loudness = [sum(x * x for x in samples[i:i + rate]) ** 0.5
                for i in range(0, len(samples) - rate + 1, rate)]
    if not loudness:
        return 0
    enough = 0.5 * sorted(loudness)[int(len(loudness) * 0.75)]
    first = next((i for i, value in enumerate(loudness) if value >= enough), 0)
    return max(0, min(first, len(loudness) - 13, 20))              # leave enough song for the reel


def first_working(candidates, deadline):
    """Download the first candidate that works (instrumentals first, at most 3 tries)."""
    random.shuffle(candidates := list(candidates))
    candidates.sort(key=lambda c: not c["instrumental"])
    for c in candidates[:3]:
        if time.monotonic() > deadline:
            break
        try:
            r_audio = download_audio(c["url"])
        except requests.RequestException as e:
            print(f"Music download problem: {e.__class__.__name__}")
            continue
        if r_audio:
            return {"audio": r_audio, "credit": c["credit"], "start": find_start(r_audio)}
    return None


def commons_track(moods, terms, deadline):
    for mood in moods:
        queries = COMMONS_QUERIES[mood]
        for query in random.sample(queries, len(queries)):
            if time.monotonic() > deadline:
                return None
            track = first_working(commons_search(query), deadline)
            if track:
                return track
    return None


def openverse_track(moods, terms, deadline):
    generic = random.sample(MOOD_QUERIES[moods[0]], len(MOOD_QUERIES[moods[0]]))
    for query in (terms + generic)[:4]:
        if time.monotonic() > deadline:
            return None
        found = [{"url": t["url"], "credit": credit_for(t), "instrumental": is_instrumental(t)}
                 for t in search(query)]
        track = first_working(found, deadline)
        if track:
            return track
    return None


def plan(mood, strict):
    """The moods to try, in order."""
    if mood not in MOOD_QUERIES:
        mood = "relatable"
    if strict:
        return [mood]
    first = AUTO_MOOD.get(mood, mood)
    return [first] + [m for m in SOFT_MOODS if m != first]


def find_track(mood, terms=None, strict=False):
    """Find and download a track.
    Returns {"audio": bytes, "credit": str, "start": seconds} or None; if None, last_problem says why.
    Any problem returns None, because a silent reel is better than no reel."""
    global last_problem
    moods = plan(mood, strict)
    terms = [] if strict else clean_terms(terms)
    problem = "none_found"
    for source in (commons_track, openverse_track):
        try:
            track = source(moods, terms, time.monotonic() + TIME_BUDGET)
        except RateLimited:
            problem = "rate_limited"
            print(f"Music: {source.__name__} is rate-limited")
            continue
        except (requests.RequestException, ValueError) as e:
            if problem != "rate_limited":
                problem = "error"
            print(f"Music: {source.__name__} failed: {e.__class__.__name__}")
            continue
        if track:
            last_problem = None
            return track
    last_problem = problem
    print(f"Music: nothing usable found ({problem}).")
    return None
