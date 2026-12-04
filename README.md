# Remote Transcribe

A self-hosted web app for turning speech into text with Whisper, running on
[Groq](https://groq.com). Click record, talk, and the transcript is in your
clipboard a second later. Or drop in a file — a voice memo, an interview, a
three-hour recording — and get it back as text, subtitles, or speaker-separated
turns.

Built for the case where you dictate faster than you type but are away from the
GPU that normally runs Whisper locally. Groq serves the same
`whisper-large-v3` at roughly 200× realtime for about four cents an hour.

## What it does

- **Record or upload.** Microphone capture in the browser, or drag in any audio
  or video file — the soundtrack is extracted for you.
- **Long recordings just work.** Audio is normalised to 16 kHz mono FLAC, and
  anything past the upload limit is split at natural pauses, transcribed in
  parallel, and stitched back together.
- **Multilingual.** All 99 Whisper languages, auto-detected or named
  explicitly. There is also a translate-to-English mode.
- **Speaker labels.** Estimated from the transcript by an LLM, or separated
  acoustically if you add an ElevenLabs key. See [Speakers](#speakers).
- **Optional cleanup pass.** Strip filler words, reformat rambling dictation
  into a structured prompt, or condense to notes. The raw transcript is always
  kept.
- **History.** Every transcript is saved with its audio, so you can replay it,
  re-run cleanup with a different preset, or export it later.
- **Fix mistakes by hand.** ✎ Edit opens the text for editing. Saving makes a
  new History entry and keeps the original, and on an uncleaned transcript the
  corrections carry through to the timestamps and subtitle exports.
- **Exports.** Plain text, SRT, WebVTT, or the raw JSON with word timings.
- **Desktop app.** A Windows installer and a Linux AppImage that bundle
  everything, so there is nothing else to install. API keys are entered in
  the app itself the first time it opens.

## Download the desktop app

The easiest way to run it on your own computer. Grab the file for your
system from the [Releases page](https://github.com/Ary-x86/Remote-Transcribe-STT/releases/latest):

| System | File | How to start it |
|---|---|---|
| Windows 10/11 (64-bit) | `RemoteTranscribe-Setup-<version>.exe` | Run it, click through the installer, then open **Remote Transcribe** from the Start menu or Desktop. |
| Linux (x86-64) | `RemoteTranscribe-<version>-x86_64.AppImage` | Make it executable (right-click → Properties → *Allow executing*, or `chmod +x RemoteTranscribe-*.AppImage`), then double-click it. |

Python and ffmpeg are bundled, so nothing else needs installing. The app
starts in the background and opens in your browser at
<http://localhost:8080> (or the next free port if 8080 is taken).

**First start:** the app asks for your Groq API key. Make one for free at
[console.groq.com/keys](https://console.groq.com/keys) and paste it in. The
optional ElevenLabs key can be added the same way, any time, under 🔑 in the
top bar.

**Stopping it:** click **Quit** in the top bar. Opening the app again while
it is still running just opens it in the browser again.

Where it keeps your things (left in place if you uninstall):

| | Windows | Linux |
|---|---|---|
| Settings and API keys | `%LOCALAPPDATA%\RemoteTranscribe\settings.env` | `~/.config/remote-transcribe/settings.env` |
| History, audio, `app.log` | `%LOCALAPPDATA%\RemoteTranscribe\data\` | `~/.local/share/remote-transcribe/` |

> **Windows says "Windows protected your PC"?** The installer isn't
> code-signed (that costs money every year), so SmartScreen doesn't know it
> yet. Click **More info → Run anyway**. The installer is built from this
> repository by GitHub Actions; see `.github/workflows/release.yml`.

## Run it from source

Use this if you want to change the code, run it on a server, or you are on
a system without a download above (macOS, ARM Linux).

### What you need

- **Python 3.11 or newer.** Check with `python3 --version` (on Windows:
  `py --version`).
- **ffmpeg**, which does all the audio work. Install it with your package
  manager: `sudo apt install ffmpeg` (Debian/Ubuntu), `sudo pacman -S ffmpeg`
  (Arch), `brew install ffmpeg` (macOS) or `winget install Gyan.FFmpeg` (Windows).
  Check with `ffmpeg -version`.
- **A Groq API key**, free from [console.groq.com/keys](https://console.groq.com/keys).

### 1. Get the code

```bash
git clone https://github.com/Ary-x86/Remote-Transcribe-STT.git
cd Remote-Transcribe-STT
```

### 2. Add your API key (or do it later in the app)

```bash
cp .env.example .env          # Windows: copy .env.example .env
```

Open `.env` and put your key after `GROQ_API_KEY=`. You can also skip this
step: when you open the app on the same computer, it asks for the key and
saves it to `.env` for you.

### 3. Install the Python packages

The app needs four packages (FastAPI, uvicorn, httpx, python-multipart).
There are two ways to install them.

**Option A: in a virtual environment (recommended).** A virtual environment
is a `.venv` folder inside the project with its own copy of the packages.
It keeps them apart from your other Python projects, and it is the way that
works everywhere: Debian, Ubuntu and Arch refuse a system-wide
`pip install` with an "externally-managed-environment" error. You create it
once:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

On Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

**Option B: without a virtual environment.** If you'd rather not, or you
already have these packages installed, install them for your user and leave
the `.venv/bin/` part off the commands below:

```bash
python3 -m pip install --user -r requirements.txt
```

If pip answers with "externally-managed-environment", your system doesn't
allow this; use option A.

### 4. Start it

```bash
.venv/bin/uvicorn app.main:app --port 8080
```

Windows: `.venv\Scripts\uvicorn app.main:app --port 8080`. Without a virtual
environment (option B): `python3 -m uvicorn app.main:app --port 8080`.

Then open <http://localhost:8080>. The server runs until you press
**Ctrl+C** in that terminal. Next time, only this step is needed: go to the
project folder and run the same command.

You can also *activate* the virtual environment once per terminal
(`source .venv/bin/activate`, or `.venv\Scripts\Activate.ps1` on Windows)
and then type just `uvicorn app.main:app --port 8080`.

### Port 8080 already in use?

If something else already uses port 8080, the server stops right away with
an error like `[Errno 98] address already in use` (Linux/macOS) or
`[WinError 10048]` (Windows). Pick any other free port, for example 8081:

```bash
.venv/bin/uvicorn app.main:app --port 8081
```

and open <http://localhost:8081> instead. Your history is the same whatever
the port; only the options you picked in the browser (model, language and
so on) are remembered per address, so set them once more.

To see what is using a port: `ss -ltnp | grep 8080` on Linux,
`lsof -i :8080` on macOS, `netstat -ano | findstr :8080` on Windows. It may
be an older copy of this app you forgot to stop.

### Shortcuts for a source checkout

- **Linux:** `linux/install.sh` adds a **FastTrans** entry to your app menu
  and Desktop. Clicking it opens a terminal, sets up the virtual environment
  the first time, starts the server and opens the browser. See
  [`linux/README.md`](linux/README.md).
- **Windows:** use the installer from the Releases page; how it is built is
  described in [`windows/README.md`](windows/README.md).

### From your phone

Set `PHONE_ACCESS=true` in `.env` and start the server however you normally
do. On startup it prints the address to open on
your phone, with a QR code if `qrencode` is installed:

```
  On your phone, open:
      https://192.168.1.23:8443      (Same Wi-Fi)
      https://100.101.102.103:8443   (Tailscale)
```

The 📱 button in the app's top bar shows the same thing. Your PC keeps
using <http://localhost:8080> exactly as before; the phone gets its own HTTPS
listener on `PHONE_PORT` (default 8443), because browsers only allow the
microphone over HTTPS.

The certificate is self-signed (made once with `openssl` and kept in
`data/tls/`), so the first visit shows a "connection isn't private" warning.
Tap **Advanced → Proceed** on Android or **Show Details → visit this
website** on iPhone. The phone has to be on the same Wi-Fi, or on Tailscale
if you use it.

> **Set `APP_PASSWORD` if you use this on a network you don't control.**
> Without it, anyone on the same Wi-Fi can open the app, read your
> transcripts, and spend your Groq credits.

### With Docker

```bash
cp .env.example .env          # add your key
docker compose up -d
```

Compose binds the app to `127.0.0.1:8080` so it is only reachable through a
reverse proxy. Change the `ports` line to `"8080:8080"` to expose it directly.
Transcripts and audio live in `./data`, which survives rebuilds.

## Deploying to a server

1. Copy the project across, create `.env`, and set **`APP_PASSWORD`** — without
   it there is no login gate and anyone who finds the port can spend your Groq
   credits. Add `ALLOW_KEY_EDITING=false` if you don't use the Docker image
   (which already sets it).
2. `docker compose up -d`.
3. Put it behind HTTPS. `Caddyfile.example` has a working config; point it at
   your domain and run `caddy run --config Caddyfile`.

> **TLS is not optional if you want the record button.** Browsers only grant
> microphone access on `localhost` or over HTTPS. Over plain HTTP to a remote
> IP the recorder is disabled and you can only upload files. The app detects
> this and tells you so rather than failing silently.

## Configuration

Everything lives in `.env` (`settings.env` for the desktop app). Only
`GROQ_API_KEY` is required.

| Variable | Default | What it does |
|---|---|---|
| `GROQ_API_KEY` | — | Required. From [console.groq.com/keys](https://console.groq.com/keys). |
| `ELEVENLABS_API_KEY` | — | Optional. Enables acoustic speaker separation. |
| `APP_PASSWORD` | — | Shared login password. Blank disables the login gate. |
| `SESSION_SECRET` | generated | Signs session cookies. Generated and persisted on first run. |
| `DEFAULT_MODEL` | `whisper-large-v3-turbo` | Model preselected in the UI. |
| `LLM_MODEL` | `openai/gpt-oss-120b` | Used for cleanup and speaker estimation. |
| `MAX_UPLOAD_BYTES` | `24000000` | Chunk threshold. Raise to ~`99000000` on Groq's dev tier. |
| `CHUNK_TARGET_SECONDS` | `600` | Preferred chunk length for long audio. |
| `CHUNK_OVERLAP_SECONDS` | `2` | Overlap between chunks, so no word is lost at a seam. |
| `MAX_CONCURRENT_CHUNKS` | `3` | Parallel requests. The free tier allows 20/min. |
| `KEEP_AUDIO` | `true` | Set `false` to keep transcripts but never store recordings. |
| `HISTORY_RETENTION_DAYS` | `30` | Age at which old transcripts are pruned. `0` keeps everything. |
| `DATA_DIR` | `./data` | Where the database and audio live. |
| `PHONE_ACCESS` | `false` | Also serve the app to phones on your network over HTTPS. See [From your phone](#from-your-phone). |
| `PHONE_PORT` | `8443` | Port for that phone listener. |
| `ALLOW_KEY_EDITING` | `true` | Lets the 🔑 window in the app add and delete API keys. Set `false` on a server. |
| `ENV_FILE` | `./.env` | Which settings file to read (and to save keys to). The desktop app uses `settings.env` in your user folder. |

Real environment variables win over the file, and keys set that way can't be
changed from the app.

### API keys in the app

On the computer the app runs on, the 🔑 button in the top bar shows which
keys are set and lets you add missing ones; the app also asks for the Groq
key on its own when there is none. Saved keys stay hidden (you only see
something like `gsk_…3fQx`) and can't be edited in place. To change one,
delete it and add the new one. Deleting takes two confirmations: the second
warns that it can't be undone and needs you to type `DELETE`.

This only works when the browser talks to the app directly on `localhost`.
From a phone, another computer, or through a reverse proxy, keys are
read-only and live in `.env` alone. The Docker image turns it off entirely
with `ALLOW_KEY_EDITING=false`.

The API keys are only ever used server-side. They are never sent to the
browser in full and never written to the database.

## Costs

Groq bills per hour of audio, with a 10-second minimum per request.

| | Turbo ($0.04/hr) | Large v3 ($0.111/hr) |
|---|---|---|
| 2-minute dictated prompt | $0.0013 | $0.0037 |
| 30-minute meeting | $0.02 | $0.06 |
| 3-hour recording | $0.12 | $0.33 |

Cleanup and speaker estimation add a fraction of a cent each. Free-tier limits
are 25 MB per file, 20 requests/minute, and 7200 seconds of audio per hour
(two audio-hours per hour, eight per day).

## Speakers

**Groq's Whisper API has no diarization.** It returns text with no notion of
who spoke. So there are two options, and they are not equivalent:

- **Estimate with an LLM** (default) sends the timestamped transcript to a Groq
  language model, which assigns speakers from conversational cues. It needs no
  extra setup and costs about a cent. But it reads the *text*, not the voices —
  dependable on clean back-and-forth, unreliable when people talk over each
  other. The UI labels it as an estimate for exactly this reason.
- **Acoustic** uses ElevenLabs Scribe v2 for real voice-based separation. Add
  `ELEVENLABS_API_KEY` to `.env` to enable it. Costs about $0.22/hour — roughly
  five times Turbo — and is worth it when attribution has to be right.

Either way, click a speaker label in the Speakers tab to rename them.

## Cleanup

After a transcript comes back, you can pick one of four presets. The raw
transcript is always kept, so you can re-run cleanup with a different preset
later without re-transcribing.

- **Raw** — Exactly what Whisper heard. No second LLM pass, no extra cost.
  Every filler word, false start, and mis-punctuation is left in.
- **Clean up** — Drops filler words (um, uh, like), stutters, and false starts,
  and fixes punctuation, capitalisation, and paragraph breaks. Your wording
  and meaning are preserved; nothing is summarised, reordered, or rephrased.
  Use this when you want a readable version of what you actually said.
- **Format as prompt** — Turns rambling dictation into a structured written
  prompt for an AI assistant. Organises the request logically, adds headings
  or bullets where they help, and makes implied structure explicit. Every
  requirement, constraint, question, and aside is preserved — nothing is
  invented and the prompt is never answered. Use this when you dictated a
  request to hand to another LLM.
- **Summary notes** — Condenses the transcript into a short context paragraph
  followed by bulleted key points, with separate headings for any decisions,
  action items, or open questions. Use this for meetings or interviews where
  you want the takeaways rather than the full text.

Clean up and Format as prompt preserve everything that was said; Summary
notes deliberately does not. Each cleanup pass costs a fraction of a cent on
top of the transcription itself.

## Known limits

- **Mixed languages in one recording.** Whisper transcribes one language at a
  time. On a genuinely bilingual conversation it may quietly translate
  everything into the dominant one. Leave the language on Auto, and consider
  ElevenLabs if it keeps getting it wrong.
- **Silence and music** can make Whisper hallucinate a stray phrase — often a
  "Thank you" or a subtitle credit. Trim dead air if you see it.
- **A failed chunk does not sink the whole transcript.** The rest still comes
  back, with a warning naming the minutes that are missing.

## Development

```bash
.venv/bin/python tests/test_pipeline.py
.venv/bin/python tests/test_keys.py
```

Both run offline — no API key needed and no credits spent.
`test_pipeline.py` builds real audio with ffmpeg to exercise silence
detection and chunk planning, then checks the stitcher against the boundary
cases that matter (an utterance re-timed across a seam, a truncated chunk
edge, a chunk that failed outright) and the export formats.
`test_keys.py` covers entering and deleting keys in the app, who is allowed
to, Quit, and the desktop launcher's folders and ports.

### Desktop builds and releases

The desktop apps are made with PyInstaller (`packaging/remote-transcribe.spec`)
from `app/desktop.py`, the launcher, plus a static ffmpeg build
(`packaging/fetch_ffmpeg.py`). GitHub Actions builds both and publishes a
release when a version tag is pushed:

```bash
# bump __version__ in app/__init__.py first
git tag v0.7.0 && git push origin v0.7.0
```

To build locally: `linux/build-appimage.sh` makes the AppImage; the Windows
steps are in [`windows/README.md`](windows/README.md). Running the launcher
from a checkout works too: `.venv/bin/python -m app.desktop`.

### Layout

```
app/
  main.py         FastAPI routes
  config.py       settings from .env
  auth.py         password login, signed cookie
  audio.py        ffmpeg: probe, normalise, split, stitch
  jobs.py         pipeline orchestration and progress
  engines/        groq.py, elevenlabs.py, shared types in base.py
  postprocess.py  LLM speaker labelling and cleanup presets
  store.py        SQLite history
  formats.py      txt / srt / vtt / json
  edits.py        carry hand edits onto the timed segments
  keys.py         API keys entered in the app, and who may change them
  desktop.py      launcher used by the desktop builds
static/           the frontend: no framework, no build step
packaging/        PyInstaller recipe, ffmpeg download, icons, release notes
linux/            AppImage build, FastTrans menu shortcut for a checkout
windows/          installer recipe (Inno Setup)
```
