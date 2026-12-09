# Credits

Paluky is built on other people's work.

## Caption fonts (`fonts/`)

All under the SIL Open Font License 1.1. Each licence, with its copyright line, is in `fonts/licenses/`.

Anton, Bangers, Bebas Neue, Hind, Hind Guntur, Kalam, Khand, Mukta, NTR, Poppins, Ramabhadra, Timmana.

## Screen fonts (`web/ui-fonts/`)

Manrope and Chivo Mono, SIL Open Font License 1.1. Licences sit beside the files.

## Caption preview (`web/vendor/jassub/`)

[JASSUB](https://github.com/ThaUnknown/jassub) 2.5.38, which runs the libass subtitle engine in the browser. Its
package states: `LGPL-2.1-or-later AND (FTL OR GPL-2.0-or-later) AND MIT AND MIT-Modern-Variant AND ISC AND NTP AND
Zlib AND BSL-1.0`. The copy here was bundled with esbuild, leaving out its GPL-licensed `requestVideoFrameCallback`
polyfill. Bundled with it: abslink (Apache-2.0), lfa-ponyfill (MIT) and throughput (MIT).

## Installed by `pip` (not stored in this repository)

| Package | Licence |
|---|---|
| FastAPI | MIT |
| Uvicorn | BSD-3-Clause |
| python-multipart | Apache-2.0 |
| faster-whisper | MIT |
| CTranslate2 | MIT |
| NumPy | BSD-3-Clause and others |
| tokenizers | Apache-2.0 |
| imageio-ffmpeg | BSD-2-Clause. The FFmpeg program inside it is a GPL version 3 build |
| yt-dlp | Unlicense |
| Deno | MIT |
| psutil | BSD-3-Clause |
| nvidia-cublas-cu12 (Windows) | NVIDIA's own licence |

## Speech models (downloaded from their makers when first needed)

| Used for | Model | Maker | Licence |
|---|---|---|---|
| English, and the English stretches in Telugu + English | [faster-whisper-large-v3-turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo) | OpenAI; converted by Mobius Labs | MIT |
| Roman Hindi and Hinglish | [Whisper-Hindi2Hinglish-Apex](https://huggingface.co/Oriserve/Whisper-Hindi2Hinglish-Apex) | Oriserve | Apache-2.0 |
| Devanagari Hindi and mixed Hinglish | [Tara](https://huggingface.co/Trelis/tara) | Trelis Research | Apache-2.0 |
| Telugu | [whisper-large-v3-vaani-telugu](https://huggingface.co/ARTPARK-IISc/whisper-large-v3-vaani-telugu) | ARTPARK, IISc | Check the model's page before commercial use |

A model you add yourself keeps its maker's licence; check it before commercial use.

## Optional program, not included

[Ollama](https://ollama.com) (MIT) can run an AI model of your choice for Paluky. The model keeps its own licence.

Paluky is not made or endorsed by Ollama, YouTube or any of the makers above.
