"""
Reel Quote Studio: web backend (step 1, the smallest possible website).
Vercel looks for a FastAPI object named `app` in a file called app.py.
"""

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(title="Reel Quote Studio")


@app.get("/", response_class=HTMLResponse)
def home():
    return "<h1>Reel Quote Studio</h1><p>The server is running.</p>"


@app.get("/api/health")
def health():
    return {"status": "ok"}
