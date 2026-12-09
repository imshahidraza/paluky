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
- Centre menu in a bordered box
- No computer or graphics card details on screen (the owner asked for this)
- Short orange capital line above the main headline; one headline word boxed, with white corner handles
- Screen fonts: Chivo Mono for display, Manrope for everything else
- Logo: lowercase orange "paluky" with a script "y", on black
- Small decoration with depth on the home screen (`depth.js`): kept clear of text and controls, hidden on narrow
  screens, still when the person asks for less motion

## Words on screen

Plain and short. Say what a button does. An error says what happened and what to do next.

## How it fits together

- `paluky/` is the Python app. `server.py` (web requests), `jobs.py` (one job at a time), `speech.py` and
  `worker.py` (the speech model, in its own process), `languages.py` (the eight language and writing choices),
  `models.py` and `convert.py` (downloading, adding and converting models), `letters.py` (Telugu and English words
  each in their own letters), `impact.py` (which words are special), `ollama.py` (the optional AI helper),
  `settings.py` (the few remembered choices).
- `web/` is plain HTML, CSS and JavaScript with no build step.
- `web/js/timeline.js` draws the timeline; the rules for changing word times are in `web/js/words.js`, where they can
  be tested. Words never overlap, and each stays inside its line. `media.py` writes `wave.bin` (the sound wave, 100
  values a second).
- `subtitles.py` on the server makes the ASS file used by **both** the preview and the export. Keep it the only
  place that decides how captions look.
- "Remove punctuation" hides marks when captions are drawn; the saved words keep them. The list of marks is in both
  `subtitles.py` and `web/js/words.js`: change them together. A word with `typed` set is shown as written.

## Rules

- Never write a key, real address or personal path into a tracked file.
- Treat video files, file names and YouTube text as untrusted.
- The app answers only on this computer; keep the checks in `server.py`.
- No online AI services and no keys: sound, video and text stay on the computer. The AI helper is spoken to only
  on a loopback address, and models it would run elsewhere are refused.
- Treat the helper model's answers as untrusted: check every one, and let it change a word's letters, never its words.
- One model is in memory at a time.
- Keep font and library licences with their files, and keep `CREDITS.md` current.
- Run `python -m pytest tests` and `npm test` before committing.
