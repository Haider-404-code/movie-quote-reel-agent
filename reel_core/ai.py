"""Talking to Google's Gemini API over plain HTTP (no extra package needed)."""

import json
import os
import re
import time

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Tried in order. "-latest" names always point at Google's newest model of that kind. If Google
# renames them, set GEMINI_MODEL to a name shown in Google AI Studio (it is tried first).
DEFAULT_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]
BUSY_CODES = (500, 502, 503, 504)     # "the service is overloaded", usually gone within seconds
RETRY_WAITS = (2, 5)                  # seconds to wait before the 2nd and 3rd try


class AIError(Exception):
    """A problem we can explain to the user (no key, busy service, bad answer)."""


def parse_json(text):
    """Models sometimes wrap JSON in code fences or add a sentence around it."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except ValueError:
                pass
    raise AIError("The AI answered in an unexpected format. Please try again.")


def _models():
    chosen = os.environ.get("GEMINI_MODEL")
    return ([chosen] if chosen else []) + [m for m in DEFAULT_MODELS if m != chosen]


def ask_json(prompt, temperature=0.4):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AIError("The server has no GEMINI_API_KEY set.")
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
    }
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}

    last_problem = "The AI request failed."
    for model in _models():
        for attempt in range(len(RETRY_WAITS) + 1):
            try:
                r = requests.post(URL.format(model=model), json=body, headers=headers, timeout=90)
            except requests.RequestException:
                last_problem = "Could not reach the AI service."
                break
            if r.ok:
                try:
                    parts = r.json()["candidates"][0]["content"]["parts"]
                    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                except (KeyError, IndexError, ValueError):
                    raise AIError("The AI returned an empty answer.")
                return parse_json(text)
            if r.status_code in BUSY_CODES:
                last_problem = f"The AI service is overloaded right now ({r.status_code}). Please try again in a minute."
                if attempt < len(RETRY_WAITS):
                    time.sleep(RETRY_WAITS[attempt])      # wait a little, then try the same model again
                    continue
                break                                      # still busy: try the next model
            if r.status_code == 429:
                last_problem = "The AI free limit was reached for now. Try again in a minute."
                break                                      # try the next model
            if r.status_code == 404:
                last_problem = f"The AI model “{model}” was not found. Set GEMINI_MODEL to a current model name."
                break
            if r.status_code in (400, 403):
                raise AIError("The AI service rejected the request. Check that GEMINI_API_KEY is valid.")
            raise AIError(f"The AI request failed ({r.status_code}).")
    raise AIError(last_problem)
