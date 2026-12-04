# Remote Transcribe for Windows

Windows gets one installer, `RemoteTranscribe-Setup-<version>.exe`, on the
[Releases page](https://github.com/Ary-x86/Remote-Transcribe-STT/releases/latest).
It installs the app with its own Python and ffmpeg, so nothing else is
needed, and adds it to the Start menu (and the Desktop, if you tick the box).

- **No admin rights needed.** It installs for your user by default, in
  `%LOCALAPPDATA%\Programs\RemoteTranscribe`.
- **API keys are asked for in the app**, the first time it opens, and kept
  in `%LOCALAPPDATA%\RemoteTranscribe\settings.env`. Change them later under
  🔑 in the top bar.
- **History** lives in `%LOCALAPPDATA%\RemoteTranscribe\data\`, together
  with `app.log`, the place to look when something goes wrong.
- **Updating:** run the newer installer; it replaces the old version in
  place and keeps your keys and history.
- **Uninstalling:** *Settings → Apps → Remote Transcribe → Uninstall*. Your
  keys and history stay in `%LOCALAPPDATA%\RemoteTranscribe`; delete that
  folder too if you want them gone.

The app has no window of its own: it runs in the background and opens in
your browser. Click **Quit** in the app's top bar to stop it. Starting it
again while it runs just opens the browser again.

Windows SmartScreen may say "Windows protected your PC", because the
installer isn't code-signed. Click **More info → Run anyway**.

---

## Building the installer

The release workflow (`.github/workflows/release.yml`) does all of this on
GitHub's Windows machines whenever a version tag is pushed. To do it by hand
on Windows, from the repo root in PowerShell:

```powershell
py -3.12 -m venv build\venv
build\venv\Scripts\pip install -r requirements.txt pyinstaller
build\venv\Scripts\python packaging\fetch_ffmpeg.py
build\venv\Scripts\pyinstaller --noconfirm --distpath build\dist --workpath build\pyinstaller packaging\remote-transcribe.spec
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" /DAppVersion=0.7.0 windows\installer.iss
```

1. `fetch_ffmpeg.py` downloads a static LGPL ffmpeg build into
   `build\ffmpeg\`.
2. PyInstaller makes `build\dist\RemoteTranscribe\`: `RemoteTranscribe.exe`
   (the launcher, `app/desktop.py`) with Python, the app, the web page and
   ffmpeg next to it. You can run that exe directly to try it.
3. [Inno Setup](https://jrsoftware.org/isinfo.php) 6.1 or newer packs that
   folder into `build\installer\RemoteTranscribe-Setup-0.7.0.exe`.

Use the version from `app/__init__.py` for `/DAppVersion`. The installer
keeps a fixed `AppId`, so a newer one upgrades an older install in place.
