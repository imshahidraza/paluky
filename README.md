# Paluky

Captions for your videos, in Indian languages, made on your own computer.

*Paluku* (పలుకు) is Telugu for "to speak".

Drop in a video or paste a YouTube link (it doesn't need existing captions), pick how the captions should be
written, fix any wrong words, choose a look, and export.

## Languages

| Spoken | Written as | Example | Speech model | Download, once |
|---|---|---|---|---|
| English | English | This is how it looks | Whisper large-v3-turbo | about 1.7 GB |
| Hindi | Devanagari | आज का मौसम अच्छा है | Tara | about 6 GB |
| Hindi | Roman | aaj ka mausam accha hai | Hindi2Hinglish Apex | about 3.3 GB |
| Hinglish | All Roman | aaj ka plan kya hai | Hindi2Hinglish Apex | (same as above) |
| Hinglish | Hindi words in Devanagari, English words in English | आज का plan क्या है | Tara | (same as Tara) |
| Telugu | Telugu script | ఈ రోజు చాలా బాగుంది | Vaani Telugu | about 6 GB |
| Telugu | Roman | ee roju chaala baagundi | Vaani Telugu, then Paluky's converter | (same as above) |

Choose the language and writing **before** the captions are made. Changing it later writes them again from the
sound, so earlier word fixes don't carry over.

## What you need

- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.10, 3.11, 3.12 or 3.13 (tick **Add python.exe to PATH**)
- 8 GB RAM or more
- An NVIDIA graphics card with 4 GB memory or more. First target: a 16 GB laptop with an RTX 3050 6 GB.
- About 20 GB of free disk space if you use every language
- Internet for the setup and for each model's first download

Without a suitable graphics card Paluky falls back to the processor. That is much slower and not yet measured.

## Start

Double-click **`start.bat`**. The first run sets everything up, then Paluky opens in your browser at
<http://127.0.0.1:7860>. Keep the black window open while you use it.

On Linux: `./start.sh`. The graphics card there also needs NVIDIA's cuBLAS library:
`.venv/bin/pip install nvidia-cublas-cu12`.

To download models ahead of time:

```
.venv\Scripts\python -m paluky.models english hinglish tara telugu
```

## Editing and exporting

- Type in any line to fix words. **Enter** cuts a line in two; **Backspace** at the start joins it to the line above.
- Change start and end times, add or delete lines, find and replace, undo and redo.
- Seven ready-made looks and 13 fonts. Change size, colours, outline, strip, movement and words per line. Drag the
  captions on the video to move them.
- Export an MP4 with the captions burned in, or download SRT, VTT or ASS caption files.

## Optional: use your own Groq key

Your computer does the work unless you choose otherwise. If it is too slow, **Groq** can write the captions using
your own API key from <https://console.groq.com/keys>.

- Works for English, Hindi in Devanagari, and Telugu (script or Roman). Hindi in Roman and both Hinglish choices
  stay on your computer, where models trained for them are used.
- The **sound of your video is sent to Groq**, and counts against your key's limits and terms. No speech model is
  downloaded for it.
- The key is saved in `data/settings.json` on your computer as plain text. It is not uploaded to GitHub. Don't share
  your `data` folder. **Remove key** deletes it.

## Privacy

Paluky listens only on your own computer (`127.0.0.1`). It uses the internet to install itself, to download speech
models from Hugging Face, to fetch a YouTube link you paste, and to talk to Groq if you chose it.

Only use videos you made or have permission to use.

## Settings

| Environment variable | Meaning | Default |
|---|---|---|
| `PALUKY_PORT` | Port | `7860` |
| `PALUKY_DEVICE` | `cpu` keeps off the graphics card | `auto` |
| `PALUKY_DATA` | Folder for your videos and projects | `data/` |
| `PALUKY_MODELS` | Folder for speech models | `models/` |
| `GROQ_API_KEY` | A Groq key, instead of saving one in the app | not set |

## Where things stand (version 0.1)

Checked with automated tests and in a browser on Linux, using made-up sample speech, tiny test models and a
stand-in for Groq. **Not yet checked:** caption accuracy with the real speech models, graphics card use, running on
Windows, a real YouTube download and the real Groq service.

## For developers

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests
npm test
```

`PALUKY_FAKE_SPEECH=1` runs the app with sample captions and no model. Design and project rules are in
[AGENTS.md](AGENTS.md); other people's work used here is listed in [CREDITS.md](CREDITS.md).
