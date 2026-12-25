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


def propose_prompt(movie, wiki_text):
    if wiki_text:
        source = ("Here is the real quotes page for this movie from Wikiquote. Choose lines that appear in "
                  "it, copied exactly:\n<<<\n" + wiki_text[:12000] + "\n>>>")
    else:
        source = ("No Wikiquote text is available, so rely only on lines you are highly confident "
                  "are word-for-word correct.")
    return f"""You help make Instagram Reels for Gen Z using lines from movies.
Movie: {movie['title']} ({movie['year']}). Plot summary, for context only: {movie['overview']}

{source}

Propose up to 6 short lines of dialogue (under 25 words each) that Gen Z would find relatable or emotional.
Rules:
- Use the exact wording spoken in the film. Never invent, merge or "improve" a line.
- If you are not sure a line is real, leave it out. A few correct lines beat many doubtful ones.
- Prefer lines that make sense on their own to someone who has not seen the movie. Avoid lines that depend on character names or plot details.
- Write each line with normal capitalization, even if the source page shows it in capital letters.
- Name the character who says each line.
Return JSON only, in this shape: {{"candidates": [{{"quote": "...", "character": "..."}}]}}"""


def review_prompt(movie, candidates):
    listing = "\n".join(
        f'{i}. "{c["quote"]}" ({c["character"]}), Wikiquote check: {c["label"]}'
        for i, c in enumerate(candidates))
    return f"""You are the second reviewer for movie lines that will appear on an Instagram Reel.
Movie: {movie['title']} ({movie['year']}). Plot summary: {movie['overview']}

Candidates:
{listing}

"Verified" means the line was found in the real Wikiquote page, "Likely" means a partial match, and
"Unverified" means it was not found. For each candidate give:
- doubt: true if the wording may be inexact, the speaker may be wrong, or it may not be from this movie. Be strict.
- score: 1 to 10 for how engaging and relatable it is for Gen Z.
- why: one short sentence on why it resonates, with no spoilers.
- hooks: 3 different on-screen hooks, each at most 8 words, about the feeling (for example "When you're overthinking at 2am"). Make no claims about the movie.
- mood: one of {", ".join(MOODS)}.
- music: 3 short phrases (2 or 3 words each) describing the sound of background music that would fit this line's feeling and the style of this movie's score, such as instruments, tempo and texture (for example "slow piano", "warm strings", "sparse ambient"). Never name artists, songs or movies.
Also write caption: exactly two short, spoiler-free sentences describing the movie, and hashtags: 8 relevant hashtags.
Return JSON only, in this shape: {{"reviews": [{{"index": 0, "doubt": false, "score": 8, "why": "...", "hooks": ["...", "...", "..."], "mood": "sad", "music": ["slow piano", "warm strings", "sparse ambient"]}}], "caption": "...", "hashtags": ["#..."]}}"""


def suggest(movie, limit=3):
    """movie is the dictionary returned by tmdb.lookup()."""
    wiki = wikiquote.find_film_quotes(movie["title"], movie["year"])
    wiki_text = wiki["text"] if wiki else ""

    # Pass 1: the AI proposes lines
    proposed = ai.ask_json(propose_prompt(movie, wiki_text), temperature=0.3).get("candidates", [])
    candidates, seen = [], set()
    for c in proposed:
        quote = str(c.get("quote", "")).strip()
        key = normalize(quote)
        if not quote or len(quote) > 200 or key in seen:
            continue
        seen.add(key)
        score = match_score(quote, wiki_text)
        candidates.append({"quote": quote, "character": str(c.get("character", "")).strip(),
                           "match": score, "label": label_for(score, bool(wiki))})
    if not candidates:
        raise ai.AIError("The AI did not find any usable lines for this movie. Try another title.")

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
        raw = r.get("hooks") if isinstance(r.get("hooks"), list) else []
        hooks = list(dict.fromkeys(str(h).strip()[:80] for h in raw if str(h).strip()))[:3]
        options.append({**c, "hooks": hooks, "ai_doubt": doubt, "ai_score": score, "mood": mood,
                        "music_terms": clean_terms(r.get("music")),
                        "why": str(r.get("why", "")).strip(), "hook": hooks[0] if hooks else "",
                        "rank": score + LABEL_BONUS[c["label"]] - (2.0 if doubt else 0.0)})
    options.sort(key=lambda o: o["rank"], reverse=True)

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
