## Download

| System | File |
|---|---|
| **Windows** 10/11, 64-bit | `RemoteTranscribe-Setup-{{VERSION}}.exe` |
| **Linux** x86-64 (glibc 2.35+, e.g. Ubuntu 22.04 and newer) | `RemoteTranscribe-{{VERSION}}-x86_64.AppImage` |

Both bundle Python and ffmpeg, so nothing else needs installing.

**Windows:** run the installer, then open *Remote Transcribe* from the Start menu. If SmartScreen says "Windows protected your PC", click **More info → Run anyway** (the installer isn't code-signed).

**Linux:** make the file executable (`chmod +x RemoteTranscribe-{{VERSION}}-x86_64.AppImage`, or right-click → Properties → *Allow executing*) and double-click it.

The app opens in your browser. The first time, it asks for your free Groq API key from [console.groq.com/keys](https://console.groq.com/keys). Click **Quit** in the top bar to stop it.

Running it on a server or from source instead: see the [README](https://github.com/Ary-x86/Remote-Transcribe-STT#run-it-from-source).
