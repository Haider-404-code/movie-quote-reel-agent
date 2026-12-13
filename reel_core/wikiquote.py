"""Fetch a movie's quote page from Wikiquote (free, no key needed)."""

import re

import requests

API = "https://en.wikiquote.org/w/api.php"
HEADERS = {"User-Agent": "ReelQuoteStudio/1.0 (personal portfolio project)"}

# Parts of a Wikiquote page that are not real dialogue
SKIP_SECTIONS = ("disputed", "misattributed", "cast", "external links", "see also",
                 "taglines", "quotes about", "references")


def _fetch_page(title):
    """Returns (page_title, plain_text) or (None, None) if the page doesn't exist."""
    r = requests.get(API, params={
        "action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
        "titles": title, "format": "json", "formatversion": 2,
    }, headers=HEADERS, timeout=20)
    r.raise_for_status()
    pages = r.json().get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return None, None
    return pages[0].get("title"), pages[0].get("extract") or ""


def _search(query):
    r = requests.get(API, params={
        "action": "query", "list": "search", "srsearch": query, "srlimit": 5,
        "format": "json", "formatversion": 2,
    }, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return [hit["title"] for hit in r.json().get("query", {}).get("search", [])]


def clean_sections(text):
    """Drop sections such as Disputed, Misattributed, Cast and External links."""
    kept, skipping = [], False
    for line in text.splitlines():
        heading = re.match(r"^\s*=+\s*(.*?)\s*=+\s*$", line)
        if heading:
            skipping = heading.group(1).lower().startswith(SKIP_SECTIONS)
            continue
        if not skipping and line.strip():
            kept.append(line.strip())
    return "\n".join(kept)


def _looks_like_film_page(text, year):
    start = text[:1500].lower()
    return str(year) in start or "film" in start


def find_film_quotes(title, year):
    """Returns {"page": ..., "text": ...} for the movie's Wikiquote page, or None."""
    guesses = [f"{title} ({year} film)", f"{title} (film)", title]
    try:
        for guess in guesses:
            page, text = _fetch_page(guess)
            if page and _looks_like_film_page(text, year):
                return {"page": page, "text": clean_sections(text)}
        for found in _search(f"{title} {year} film"):
            page, text = _fetch_page(found)
            if page and _looks_like_film_page(text, year):
                return {"page": page, "text": clean_sections(text)}
    except requests.RequestException:
        return None
    return None
