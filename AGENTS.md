# Paluky: notes for whoever works on it (people and AI assistants)

## What it is

A captions-only app for Indian creators: video or YouTube link in, styled and editable captions out. Keep it to
captions. First target machine: 16 GB RAM, RTX 3050 6 GB, i5-13450HX. Minimum: 8 GB RAM and a 4 GB NVIDIA card.

## Look and feel

The owner chose the style of <https://sheryians.com/> as Paluky's theme. Keep to it in every new screen. Take the
mood only: never copy that site's logo, words, pictures or code.

- Black page, one warm glow (`#200d07`) at the top, a faint grid
- Thin borders (`#2a2523`), rounded corners, no heavy shadows
- One accent: orange `#fe5c00`. Black text on orange buttons
- Centre menu in a bordered box; status shown in an orange outlined pill
- Short orange capital line above the main headline; one headline word boxed, with white corner handles
- Screen fonts: Chivo Mono for display, Manrope for everything else
- Logo: lowercase orange "paluky" with a script "y", on black

## Words on screen

Plain and short. Say what a button does. An error says what happened and what to do next.

## How it fits together

- `paluky/` is the Python app. `server.py` (web requests), `jobs.py` (one job at a time), `speech.py` and
  `worker.py` (the speech model, in its own process), `groq.py` (optional cloud choice), `languages.py` (the seven
  language and writing choices), `models.py` and `convert.py` (downloading and converting models).
- `web/` is plain HTML, CSS and JavaScript with no build step.
- `subtitles.py` on the server makes the ASS file used by **both** the preview and the export. Keep it the only
  place that decides how captions look.

## Rules

- Never write a key, real address or personal path into a tracked file.
- Treat video files, file names and YouTube text as untrusted.
- The app answers only on this computer; keep the checks in `server.py`.
- Sound leaves the computer only when the person chose an outside service and gave their own key. Say so on screen.
- Only the one speech model in use is loaded.
- Keep font and library licences with their files, and keep `CREDITS.md` current.
- Run `python -m pytest tests` and `npm test` before committing.
