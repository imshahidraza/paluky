# Paluky

Captions for your videos, in Indian languages, made on your own computer.

*Paluku* (పలుకు) is Telugu for "to speak".

Drop in a video or paste a YouTube link (it doesn't need existing captions), pick how the captions should be
written, fix any wrong words, choose a look, and export.

## Languages

| Spoken | Written as | Example | Suggested speech model | Download, once |
|---|---|---|---|---|
| English | English | This is how it looks | Whisper large-v3-turbo | about 1.7 GB |
| Hindi | Devanagari | आज का मौसम अच्छा है | Tara | about 6 GB |
| Hindi | Roman | aaj ka mausam accha hai | Hindi2Hinglish Apex | about 3.3 GB |
| Hinglish | All Roman | aaj ka plan kya hai | Hindi2Hinglish Apex | (same as above) |
| Hinglish | Hindi words in Devanagari, English words in English | आज का plan क्या है | Tara | (same as Tara) |
| Telugu | Telugu script | ఈ రోజు చాలా బాగుంది | Vaani Telugu | about 6 GB |
| Telugu | Roman | ee roju chaala baagundi | Vaani Telugu, then Paluky's converter | (same as above) |
| Telugu | Telugu words in Telugu, English words in English | ఈ రోజు new video చేద్దాం | Whisper large-v3-turbo and Vaani Telugu, taking turns | (both of the above) |

Choose the language and writing **before** the captions are made. Changing it later writes them again from the
sound, so earlier word fixes don't carry over.

### Telugu and English together

Use this for Telugu with English words in it, and for English videos with some Telugu. No single model is trusted
with both yet, so Paluky does it in steps:

1. It listens for the pauses and decides which language each stretch of speech is in.
2. The English model writes the English stretches and the Telugu model writes the Telugu ones.
3. Words still in the wrong letters ("వీడియో" for "video", "chala" for "చాలా") are repaired from Paluky's word lists,
   and by your AI helper if you chose one.

Expect to fix some words. A single English word inside a Telugu sentence is only changed to English letters if it
is on the list or the AI helper catches it. This choice has not yet been measured on real speech.

## Your own speech model

Under **Which speech model should listen?** choose **Use your own model…** and type either:

- a model's name on Hugging Face, such as `openai/whisper-large-v3` (or paste its page address), or
- the full path of a model folder on your computer.

It must be a **Whisper** model, published as `.safetensors` files or in CTranslate2 form. Other kinds of model,
`.gguf`, `.ggml` and the older PyTorch `.bin` files can't be used. Everything runs on your computer. Bigger models
need more memory. A model that isn't made for a language will write it badly, so go back to the suggested one if the
captions come out wrong.

## Special word in key lines

On a few main lines, one word gets its own lettering, size, colour and movement; the other lines stay simple.

- About one line in five by default, never two lines in a row. Choose **How often** in the Style tab.
- The looks **Spotlight**, **Big Moment**, **Sticker** and **Neon** use it. New videos start with Spotlight.
- Change or clear the word of any line in the Words tab (**Special word**).
- Four letterings, six movements, in the same line or on a line of its own. Hindi and Telugu have fewer lettering
  styles than English, and "letter by letter" works on English letters only.
- What you see in the preview is what gets exported.

Paluky picks the words with simple rules (numbers, strong words, names, stretched or stressed words). An AI helper
usually chooses better.

## AI helper (optional, with Ollama)

Install [Ollama](https://ollama.com), download any text model in it, then choose it under **AI helper**. It picks
the special words, and in Telugu + English it repairs letters. It is only allowed to change a word's letters, not to
translate it. Only models stored on your computer are listed; Ollama's cloud models are left out. A model of 3 to 4
billion parameters is a sensible size for a 4 to 6 GB card. If it fails, Paluky says so and uses its own rules.

## What you need

- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.10, 3.11, 3.12 or 3.13 (tick **Add python.exe to PATH**)
- 8 GB RAM or more
- An NVIDIA graphics card with 4 GB memory or more. First target: a 16 GB laptop with an RTX 3050 6 GB.
- About 20 GB of free disk space if you use every language
- Internet for the setup and for each model's first download

Without a suitable graphics card Paluky falls back to the processor. That is much slower and not yet measured. The
black window says which one is being used.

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
- Eleven ready-made looks and 13 fonts. Change size, colours, outline, strip, movement and words per line. Drag the
  captions on the video to move them.
- **Remove punctuation** (Style tab) hides `, . ? ! ; : " ( ) …` and `।` in the video and the caption files. A mark
  you type after turning it on stays. `don't`, `3.5`, `10,000`, `50%` and `₹500` are left as they are. Your text isn't
  changed: turn the switch off and the marks come back.
- Export an MP4 with the captions burned in, or download SRT, VTT or ASS caption files.

### A missed word: the timeline

Under the video, the sound is drawn as a wave and every word is a block placed where it is said.

| To | Do this |
|---|---|
| Add a missed word | Click an empty spot in the word row (or play to the spot and press **+ Add word**), type it, press **Enter** |
| Move a word | Drag its block |
| Make it start or end earlier or later | Drag the left or right end of its block |
| Change its spelling | Click it twice |
| Delete it | Click it, then press **Delete word** or the Delete key |
| See more or less of the video at once | **−** and **+**, or Ctrl with the mouse wheel |

If there is no quiet gap where you add a word, the word beside it gives up some of its time. **Undo** reverses any of
these.

### Keys

| Key | Does |
|---|---|
| Space | Play or pause |
| ← → | Go back or forward 2 seconds |
| ↑ ↓ | Volume up or down |
| Ctrl+Z, Ctrl+Y | Undo, redo |
| Esc | Leave a text box, so the keys work the video again |

While you type in a text box, these keys type as usual.

## Privacy

Paluky listens only on your own computer (`127.0.0.1`), and the captions are made there: no sound, video or text is
sent to an online service. It uses the internet to install itself, to download speech models from Hugging Face, and
to fetch a YouTube link you paste.

Only use videos you made or have permission to use.

## Updating from an older version

Copy the new files over the old folder, keeping `data/`, `models/` and `.venv/`. Your videos and downloaded models
carry on working. From version 0.2, Paluky no longer uses Groq, and removes a saved Groq key the first time it
starts.

## Settings

| Environment variable | Meaning | Default |
|---|---|---|
| `PALUKY_PORT` | Port | `7860` |
| `PALUKY_DEVICE` | `cpu` keeps off the graphics card | `auto` |
| `PALUKY_DATA` | Folder for your videos and projects | `data/` |
| `PALUKY_MODELS` | Folder for speech models | `models/` |
| `PALUKY_OLLAMA_URL` | Where Ollama answers (this computer only) | `http://127.0.0.1:11434` |

## Where things stand (version 0.3)

Checked with automated tests and in a browser on Linux, using made-up sample speech, tiny test models and a
stand-in for Ollama. **Not checked by these tests:** caption accuracy with the real speech models (Telugu + English
especially), a real Ollama model, graphics card use, Windows, a real YouTube download, and the timeline with a real
long video or on a touch screen.

## For developers

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests
npm test
```

`PALUKY_FAKE_SPEECH=1` runs the app with sample captions and no model. Design and project rules are in
[AGENTS.md](AGENTS.md); other people's work used here is listed in [CREDITS.md](CREDITS.md).
