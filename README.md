# Movie Quote Reel Agent

A Python automation that turns a relatable movie quote into a 12-second Instagram Reel and posts it to my account, after I approve a draft.

<!-- Add a screenshot or GIF of a finished reel here: ![Example reel](docs/example.png) -->

## What it does

1. Picks the next unused quote from `quotes.json` (30 Gen Z relatable lines, tagged by mood).
2. Fetches the movie's poster and backdrop from the TMDB API.
3. Builds a 1080x1920 video with the poster, the quote and the credit line, using Pillow and ffmpeg.
4. Adds background music chosen at random from a folder that matches the quote's mood.
5. Writes the caption (short movie description, hashtags, TMDB credit).
6. Shows me a draft and a Google link to verify the quote. I choose to post, skip, or quit.
7. Uploads the video to Cloudinary and publishes it through the Instagram Graph API.

## Why a human approval step?

AI-written and remembered quotes are often wrong. The script prints a verification link for every quote and never posts without my confirmation.

## Tech stack

Python, Pillow, ffmpeg, TMDB API, Cloudinary, Instagram Graph API (Meta, Unified login)

## Setup

1. Install Python 3.10+ and [ffmpeg](https://ffmpeg.org) (make sure `ffmpeg` runs in your terminal).
2. Install packages: `pip install -r requirements.txt`
3. Create the music folders and add your own tracks (see "Music" below).
4. Set these environment variables (on Windows use `setx NAME "value"`, then open a new terminal):

| Variable | Purpose |
|---|---|
| `TMDB_API_KEY` | Poster images from TMDB (free key) |
| `CLOUDINARY_URL` | Hosts the video so Instagram can fetch it |
| `IG_ACCESS_TOKEN` | Instagram token from your Meta app (posting only) |
| `IG_USER_ID` | Numeric ID of your Instagram professional account (posting only) |

Never commit keys or tokens. They are read from the environment and nothing is stored in the code.

5. Run: `python movie_reel_agent.py`

## Music

The repository does not include any music, because tracks have their own licenses. Create folders like this and add tracks you have the right to use:

```
music/
  sad/
  hope/
  rock/
  mystery/
```

Folders are matched to quote moods in the `MOOD_FOLDERS` setting inside the script. A quote can also name its own folder with `"music_folder"` in `quotes.json`. If no tracks are found, the reel is made without sound. If a track's license requires credit, add it to the caption.

## Instagram setup notes

Posting needs an Instagram Creator or Business account and a Meta developer app. The app can stay in development mode when you only post to your own account. Meta's setup screens change often, so follow the current Meta documentation.

## Credits

This product uses the TMDB API but is not endorsed or certified by TMDB.

Movie posters and quotes belong to their respective rights holders and are used here for a personal, non-commercial project with credit. Please check licensing and copyright rules before using this code for anything else.

## Roadmap

- On-screen hook line and text animation
- Quote verification against Wikiquote
- Scheduled daily posting and a post log
- Analytics on which moods perform best
- A web version that generates a downloadable reel from a movie name
- Example image of reel
- <img width="616" height="326" alt="image" src="https://github.com/user-attachments/assets/9114133a-dac1-4ad1-9012-eca5d6c05637" />

