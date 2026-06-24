# Screen Recorder

Lightweight screen recorder for Ubuntu 24.04 LTS (Wayland).

**Stack:** Python 3.12 · PyQt6 · FFmpeg · PipeWire · xdg-desktop-portal

---

## Quick install

```bash
git clone <repo-url> screen-recorder
cd screen-recorder
bash install.sh
```

Then run:
```bash
screen-recorder
# or launch from the application menu
```

---

## Manual setup (development)

### System dependencies

```bash
sudo apt install \
    ffmpeg pipewire \
    xdg-desktop-portal xdg-desktop-portal-gnome \
    python3-dbus python3-gi python3-venv
```

### Python environment

```bash
python3 -m venv .venv
source .venv/bin/activate

# PyGObject and dbus-python are better from system packages on Ubuntu
export PYTHONPATH="/usr/lib/python3/dist-packages:$PYTHONPATH"

pip install PyQt6>=6.6.0
python main.py
```

---

## Usage

1. Click **⏺ Start Recording** — the system screen picker dialog appears
2. Select a monitor or window to capture
3. Recording begins; elapsed time is shown
4. Click **⏹ Stop Recording** — file saved to `~/Videos/recording_YYYY-MM-DD_HH-MM-SS.mp4`
5. Click **⚙ Settings** to change the output directory

---

## Logs

The app writes detailed debug logs to:

```text
~/.local/state/screen-recorder/screen-recorder.log
```

If `XDG_STATE_HOME` is set, logs are written under:

```text
$XDG_STATE_HOME/screen-recorder/screen-recorder.log
```

Log files rotate automatically after they grow, keeping up to 5 backups.

---

## Audio

| Source | Behaviour |
|---|---|
| Microphone | Captured automatically if a mic is detected via PulseAudio/PipeWire |
| System audio | Captured via `.monitor` source if available |
| Both present | Mixed with `amix` into a single stereo AAC track |
| None found | Video-only recording (no crash) |

---

## Project structure

```
screen-recorder/
├── main.py                        # Entry point
├── pyproject.toml                 # Package metadata
├── requirements.txt               # Pip dependencies
├── install.sh                     # One-shot installer
├── screen-recorder.desktop        # Desktop entry
└── app/
    ├── audio.py                   # Mic/sysaudio enumeration + FFmpeg arg builders
    ├── portal.py                  # xdg-desktop-portal ScreenCast handshake
    ├── recording_service.py       # FFmpeg subprocess lifecycle
    ├── settings.py                # QSettings-backed persistent config
    ├── utils.py                   # Timestamped filename helper
    └── ui/
        ├── main_window.py         # Main window + FFmpeg pipeline builder
        └── settings_dialog.py     # Output directory picker dialog
```

---

## Requirements

- Ubuntu 24.04 LTS (Wayland session)
- Python 3.12+
- FFmpeg 6+
- PipeWire
- xdg-desktop-portal + xdg-desktop-portal-gnome
