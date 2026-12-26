"""Movie lookup using the TMDB API (https://www.themoviedb.org)."""

import os
from io import BytesIO

import requests
from PIL import Image

API = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p"


class MovieError(Exception):
    """A problem we can explain to the user (no key, movie not found, TMDB down)."""

    def __init__(self, message, status=404):
        super().__init__(message)
        self.status = status      # the HTTP status code the website should answer with


def _get(path, **params):
    key = os.environ.get("TMDB_API_KEY")
    if not key:
        raise MovieError("The server has no TMDB_API_KEY set.", status=500)
    try:
        r = requests.get(f"{API}{path}", params={"api_key": key, **params}, timeout=20)
        if r.status_code == 404:
            raise MovieError("That movie was not found on TMDB.", status=404)
        r.raise_for_status()
    except requests.RequestException as e:
        raise MovieError(f"TMDB request failed: {e.__class__.__name__}", status=502)
    return r.json()


def find_movie(title, year=None):
    """Best match for a movie title (and release year, if given), or None."""
    params = {"query": title, "include_adult": "false"}
    if year:
        params["year"] = year
    results = _get("/search/movie", **params).get("results", [])
    return results[0] if results else None


def pick_backdrops(movie_id, limit=4):
    """Best-rated backdrops, preferring ones without text printed on them."""
    backdrops = _get(f"/movie/{movie_id}/images", include_image_language="null").get("backdrops", [])
    textless = [b for b in backdrops if b.get("iso_639_1") is None]
    pool = textless if len(textless) >= 2 else backdrops
    pool = sorted(pool, key=lambda b: b.get("vote_average", 0), reverse=True)
    return [b["file_path"] for b in pool[:limit]]


def suggest_titles(text, limit=8):
    """Movies with the same or a similar name, for the list under the search box."""
    found = _get("/search/movie", query=text, include_adult="false").get("results", [])[:limit]
    return [{"id": m["id"], "title": m["title"], "year": (m.get("release_date") or "")[:4] or "n/a",
             "thumb": f"{IMG}/w92{m['poster_path']}" if m.get("poster_path") else None}
            for m in found]


def lookup(title, year=None, movie_id=None):
    """Everything the website needs to show about a movie. An id picks that exact movie."""
    movie = _get(f"/movie/{int(movie_id)}") if movie_id else find_movie(title, year)
    if not movie:
        raise MovieError(f"No movie found for “{title}”.")
    year = (movie.get("release_date") or "")[:4] or "n/a"
    poster = movie.get("poster_path")
    backdrop_paths = pick_backdrops(movie["id"])
    return {
        "id": movie["id"],
        "title": movie["title"],
        "year": year,
        "overview": movie.get("overview") or "",
        "poster": f"{IMG}/w500{poster}" if poster else None,
        "backdrops": [f"{IMG}/w780{p}" for p in backdrop_paths],
        # Raw file paths, used by the reel renderer to download sharper versions
        "poster_path": poster,
        "backdrop_paths": backdrop_paths,
    }


def fetch_image(path, size="original", max_side=2200):
    """Download one TMDB image by its file path (like "/abc.jpg") and return it as a Pillow image."""
    try:
        r = requests.get(f"{IMG}/{size}{path}", timeout=30)
        r.raise_for_status()
        img = Image.open(BytesIO(r.content))
        img.thumbnail((max_side, max_side))          # keeps memory use under control
        return img.convert("RGB")
    except Exception:
        raise MovieError("Could not download a movie image.", status=502)


def all_images(movie_id, limit=10):
    """File paths of this movie's best-rated posters and scenes, for the picker."""
    data = _get(f"/movie/{int(movie_id)}/images", include_image_language="en,null")
    def best(kind):
        found = sorted(data.get(kind, []), key=lambda i: i.get("vote_average", 0), reverse=True)
        return [i["file_path"] for i in found[:limit]]
    return {"posters": best("posters"), "scenes": best("backdrops")}


def check_paths(movie_id, paths):
    """Accept only pictures that belong to this movie, never an address a visitor typed."""
    found = all_images(movie_id)
    allowed = set(found["posters"] + found["scenes"])
    if any(p not in allowed for p in paths):
        raise MovieError("That picture does not belong to this movie.", status=400)
    return paths


def reel_assets(movie_id, chosen=None):
    """Title, year and larger images used to build a reel. Everything comes from TMDB by id,
    so the website never downloads pictures from addresses a visitor typed."""
    movie = _get(f"/movie/{int(movie_id)}")
    poster = movie.get("poster_path")
    return {
        "title": movie["title"],
        "year": (movie.get("release_date") or "")[:4] or "n/a",
        "poster": f"{IMG}/w780{poster}" if poster else None,
        "backdrops": [f"{IMG}/original{p}" for p in check_paths(movie_id, chosen)] if chosen
                     else [f"{IMG}/w1280{p}" for p in pick_backdrops(int(movie_id), limit=3)],
    }


def title_logo(movie_id):
    """The movie's official title art, or None (then the reel writes the title as text)."""
    try:
        logos = _get(f"/movie/{int(movie_id)}/images", include_image_language="en").get("logos", [])
        logos = [i for i in logos if i["file_path"].endswith(".png")]
        best = max(logos, key=lambda i: i.get("vote_average", 0))
        r = requests.get(f"{IMG}/w500{best['file_path']}", timeout=20)
        r.raise_for_status()
        img = Image.open(BytesIO(r.content)).convert("RGBA")
        grey = img.convert("L").resize((100, 50)).getdata()
        solid = [g for g, a in zip(grey, img.getchannel("A").resize((100, 50)).getdata()) if a > 128]
        return img if solid and sum(solid) / len(solid) > 80 else None    # dark art would vanish
    except (MovieError, requests.RequestException, OSError, ValueError, KeyError):
        return None
