"""Entry point of the desktop builds (Windows .exe, Linux AppImage)."""

from app.desktop import main

if __name__ == "__main__":
    raise SystemExit(main())
