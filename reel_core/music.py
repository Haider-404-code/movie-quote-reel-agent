"""Free background music from Openverse (https://openverse.org), with the credit line to go with it.

Openverse is a search engine for openly licensed media. It needs no account and no key. Its audio
comes from sources such as Jamendo and Freesound, and each result carries its license and a ready-made
credit text.
"""

import random
import time

import requests

OPENVERSE_URL = "https://api.openverse.org/v1/audio/"
HEADERS = {"User-Agent": "ReelQuoteStudio/1.0 (portfolio project)"}

# A public website cannot know how visitors will use a reel (maybe on a business page), so only
# licenses that allow commercial use and changes are accepted: CC0, public domain, and CC BY (credit needed).
# NC (non-commercial), ND (no changes) and SA (share-alike) tracks are skipped on purpose.
ALLOWED_LICENSES = {"cc0", "pdm", "by"}

MAX_DOWNLOAD_BYTES = 3_000_000      # a reel only needs the first ~25 seconds of a song
MIN_SECONDS = 25
TIME_BUDGET = 25                    # give up on music after this many seconds; a silent reel beats a slow one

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


def search(query, page):
    r = requests.get(OPENVERSE_URL, headers=HEADERS, timeout=15, params={
        "q": query, "category": "music", "page_size": 20, "page": page,
        "license": ",".join(sorted(ALLOWED_LICENSES)),
    })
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


def find_track(mood):
    """Find and download a track for this mood.
    Returns {"audio": bytes, "credit": str, "start": seconds} or None.
    Any problem (network, no match, too slow) returns None, because a silent reel is better than no reel."""
    deadline = time.monotonic() + TIME_BUDGET
    queries = MOOD_QUERIES.get(mood, MOOD_QUERIES["relatable"])[:]
    random.shuffle(queries)
    try:
        for query in queries[:3]:
            if time.monotonic() > deadline:
                return None
            candidates = []
            for page in (random.randint(1, 3), 1):
                candidates = search(query, page)
                if candidates:
                    break
            random.shuffle(candidates)
            candidates.sort(key=lambda t: not is_instrumental(t))      # instrumentals first
            for item in candidates[:3]:
                if time.monotonic() > deadline:
                    return None
                try:
                    audio = download_audio(item["url"])
                except requests.RequestException:
                    continue
                if audio:
                    return {"audio": audio, "credit": credit_for(item),
                            "start": 10 if duration_seconds(item) >= 40 else 0}
    except requests.RequestException:
        return None
    return None
