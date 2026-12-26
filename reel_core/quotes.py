"""Find relatable, real movie quotes: AI proposes, Wikiquote verifies, a second AI call reviews."""

import difflib
import re

from . import ai, wikiquote

MOODS = ("sad", "heartbreak", "funny", "relatable", "hope", "mystery", "rock")
LABEL_BONUS = {"Verified": 3.0, "Likely": 1.5, "Unverified": 0.0}


def normalize(text):
    text = text.lower().replace("’", "'").replace("‘", "'")
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def clean_terms(terms, limit=3):
    """Keep only short plain-word phrases, because they go into a search query."""
    if not isinstance(terms, list):
        return []
    cleaned = []
    for t in terms:
        t = re.sub(r"[^a-zA-Z ]+", " ", str(t))
        t = re.sub(r"\s+", " ", t).strip().lower()
        if 3 <= len(t) <= 30 and t not in cleaned:
            cleaned.append(t)
    return cleaned[:limit]


def match_score(quote, wiki_text):
    """0 to 1: how much of the quote appears, in order, in the real Wikiquote text."""
    q_words = normalize(quote).split()
    if not q_words or not wiki_text:
        return 0.0
    lines = [normalize(line) for line in wiki_text.splitlines() if line.strip()]
    if " ".join(q_words) in " ".join(lines):
        return 1.0
    windows = lines + [lines[i] + " " + lines[i + 1] for i in range(len(lines) - 1)]
    need = min(3, len(q_words))
    best = 0.0
    q_set = set(q_words)
    for window in windows:
        w_words = window.split()
        if len(q_set & set(w_words)) < 0.4 * len(q_set):
            continue                                   # cheap skip: hardly any shared words
        blocks = difflib.SequenceMatcher(None, q_words, w_words, autojunk=False).get_matching_blocks()
        matched = sum(b.size for b in blocks if b.size >= need)
        best = max(best, matched / len(q_words))
    return round(best, 2)


def label_for(score, page_found):
    if not page_found:
        return "Unverified"
    if score >= 0.9:
        return "Verified"
    if score >= 0.7:
        return "Likely"
    return "Unverified"


STYLES = {
    "any": "a mix of different feelings",
    "funny": "funny, witty",
    "sad": "sad, emotional",
    "happy": "happy, warm, uplifting",
    "lesson": "carrying a clear life lesson",
    "romantic": "romantic",
}


def propose_prompt(movie, wiki_text, style="any"):
    if wiki_text:
        source = ("Here is the real quotes page for this movie from Wikiquote. Choose lines that appear in "
                  "it, copied exactly:\n<<<\n" + wiki_text[:60000] + "\n>>>")
    else:
        source = ("No Wikiquote text is available, so rely only on lines you are highly confident "
                  "are word-for-word correct.")
    return f"""You help make Instagram Reels for Gen Z using lines from movies.
Movie: {movie['title']} ({movie['year']}). Plot summary, for context only: {movie['overview']}

{source}

Propose up to 10 short two-line exchanges: one character speaks and another replies in the same moment.
Type wanted: {STYLES[style]}. Every one must be relatable or teach something about life.
Rules:
- Exact wording from the film. Never invent, merge or pair lines from different moments.
- Each line under 100 characters. Put the film's most famous and most loved moments first, especially between its main characters.
- Variety: take them from different parts of the whole film and use different pairs of characters.
- If one character says a great line while another only listens, use it: give that line, then the
  listener as the second speaker with the quote "...". Never invent words for the listener.
- Normal capitalization. Name each speaker.
Return JSON only: {{"candidates": [{{"lines": [{{"character": "...", "quote": "..."}}, {{"character": "...", "quote": "..."}}]}}]}}"""


def review_prompt(movie, candidates):
    listing = "\n".join(
        f'{i}. ' + " / ".join(f'{x["character"]}: "{x["text"]}"' for x in c["lines"]) + f' (check: {c["label"]})'
        for i, c in enumerate(candidates))
    return f"""You review two-line movie exchanges for an Instagram Reel.
Movie: {movie['title']} ({movie['year']}). Plot summary: {movie['overview']}
{listing}
For each give: doubt (true if wording or speakers may be wrong, or the second line does not directly answer
the first; a second line of "..." is a silent listener and is fine; be strict), score (1-10 engagement), why (one short spoiler-free sentence), mood (one of
{", ".join(MOODS)}), music (3 phrases of 2-3 words describing fitting background music, no artists or titles).
Also write caption (two short spoiler-free sentences about the movie) and 8 hashtags.
Return JSON only: {{"reviews": [{{"index": 0, "doubt": false, "score": 8, "why": "...", "mood": "sad", "music": ["..."]}}], "caption": "...", "hashtags": ["#..."]}}"""


def follows(first, second, wiki_text):
    """True if Wikiquote has the reply on the same line as the first, or just after it."""
    rows = [normalize(r) for r in wiki_text.splitlines() if r.strip()]
    a, b = normalize(first), normalize(second)
    return any(a in row and any(b in later for later in rows[i:i + 3]) for i, row in enumerate(rows))


def suggest(movie, style="any", limit=4):
    """movie is the dictionary returned by tmdb.lookup()."""
    wiki = wikiquote.find_film_quotes(movie["title"], movie["year"])
    wiki_text = wiki["text"] if wiki else ""

    # Pass 1: the AI proposes lines
    proposed = ai.ask_json(propose_prompt(movie, wiki_text, style if style in STYLES else "any"), temperature=0.6).get("candidates", [])
    candidates, seen = [], set()
    for c in proposed:
        raw = c.get("lines") if isinstance(c, dict) else None
        if not isinstance(raw, list) or len(raw) != 2:
            continue
        lines = [{"character": str(x.get("character", "")).strip()[:40], "text": str(x.get("quote", "")).strip()}
                 for x in raw if isinstance(x, dict)]
        key = " ".join(normalize(x["text"]) for x in lines)
        if len(lines) != 2 or any(not x["text"] or len(x["text"]) > 120 for x in lines) or key in seen:
            continue
        seen.add(key)
        spoken = [x["text"] for x in lines if x["text"].strip(". …")]
        if not spoken or lines[0]["text"] not in spoken:
            continue
        score = min(match_score(t, wiki_text) for t in spoken)
        label = label_for(score, bool(wiki))
        if label == "Verified" and len(spoken) == 2 and not follows(lines[0]["text"], lines[1]["text"], wiki_text):
            label = "Likely"                       # both real, but maybe not said to each other
        candidates.append({"lines": lines, "label": label})
    if not candidates:
        raise ai.AIError("The AI did not find a usable exchange. Try again or write your own.")

    # Code (not the AI) decided the labels above. Pass 2: a separate AI call reviews and ranks.
    review = ai.ask_json(review_prompt(movie, candidates), temperature=0.4)
    by_index = {r.get("index"): r for r in review.get("reviews", []) if isinstance(r, dict)}

    options = []
    for i, c in enumerate(candidates):
        r = by_index.get(i, {})
        try:
            score = float(r.get("score", 5))
        except (TypeError, ValueError):
            score = 5.0
        doubt = bool(r.get("doubt", False))
        mood = r.get("mood") if r.get("mood") in MOODS else "relatable"
        options.append({**c, "ai_doubt": doubt, "mood": mood,
                        "music_terms": clean_terms(r.get("music")), "why": str(r.get("why", "")).strip(),
                        "rank": score + LABEL_BONUS[c["label"]] - (2.0 if doubt else 0.0)})
    options.sort(key=lambda o: o["rank"], reverse=True)

    varied, pairs = [], set()
    for o in options:                                  # one per pair of speakers first
        pair = frozenset(x["character"].lower() for x in o["lines"])
        if pair not in pairs:
            pairs.add(pair)
            varied.append(o)
    options = varied + [o for o in options if o not in varied]

    hashtags = [h if h.startswith("#") else "#" + h
                for h in (str(x).strip().replace(" ", "") for x in review.get("hashtags", [])) if h][:8]
    return {
        "movie": {"title": movie["title"], "year": movie["year"]},
        "wikiquote": {"found": bool(wiki), "page": wiki["page"] if wiki else None,
                      "chars": len(wiki_text)},
        "options": options[:limit],
        "caption": str(review.get("caption", "")).strip(),
        "hashtags": hashtags,
    }
