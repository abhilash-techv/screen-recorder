# Screen Recorder

Lightweight screen recorder for Ubuntu 24.04 LTS (Wayland).  
Records screen, microphone, and system audio into a timestamped MP4.

**Stack:** Python 3.12 · PyQt6 · GStreamer · PipeWire · xdg-desktop-portal

---

## Requirements

- Ubuntu 24.04 LTS in a **Wayland** session
- Python 3.12+
- Internet connection (installer downloads `uv` and `PyQt6` if not present)

---

## Install

```bash
git clone <repo-url> screen-recorder
cd screen-recorder
bash install.sh
```

The installer will:
1. Install system dependencies via `apt` (GStreamer, PipeWire, python3-dbus, etc.)
2. Install `uv` if not already present
3. Create a Python venv with `PyQt6` under `~/.local/share/screen-recorder/`
4. Write a launcher to `~/.local/bin/screen-recorder`
5. Register a desktop entry (appears in the application menu)

---

## Run

```bash
# From terminal
screen-recorder

# Or open the application menu and search for "Screen Recorder"
```

> **First run:** Make sure `~/.local/bin` is in your PATH.  
> If not, add this to `~/.bashrc` or `~/.profile` and restart your terminal:
> ```bash
> export PATH="$HOME/.local/bin:$PATH"
> ```

---

## Upgrade

```bash
cd screen-recorder          # your cloned repo
git pull
bash install.sh             # prompts to reinstall
```

---

## Uninstall

```bash
bash install.sh --remove
```

Removes `~/.local/share/screen-recorder/`, the launcher, and the desktop entry.  
Does **not** remove apt-installed system packages.

---

## Usage

| Step | Action |
|---|---|
| 1 | Click **⏺ Start Recording** |
| 2 | Select a monitor or window in the system screen picker |
| 3 | Recording runs; elapsed time shown in the window |
| 4 | Click **⏹ Stop Recording** |
| 5 | File saved to `~/Videos/recording_YYYY-MM-DD_HH-MM-SS.mp4` |

Click **⚙ Settings** to change the output directory.

---

## Audio

| Source | Behaviour |
|---|---|
| Microphone | Captured as mono (plays through both L and R speakers) |
| System audio | Captured as stereo |
| Both present | Mixed at 50% each to avoid clipping |
| None found | Video-only recording — no error |

---

## Logs

```
~/.local/state/screen-recorder/screen-recorder.log
```

Rotates automatically; keeps up to 5 backups.

---

## Development setup

```bash
# System deps
sudo apt install \
    gstreamer1.0-tools gstreamer1.0-pipewire \
    gstreamer1.0-plugins-good gstreamer1.0-plugins-ugly gstreamer1.0-libav \
    pipewire pipewire-pulse \
    xdg-desktop-portal xdg-desktop-portal-gnome \
    python3-dbus python3-gi

# Python env (uv)
uv venv --system-site-packages
source .venv/bin/activate
uv pip install PyQt6

# Run
python main.py
```

---

## Project structure

```
screen-recorder/
├── main.py                    # Entry point + logging setup
├── pyproject.toml             # Package metadata (uv/pip)
├── install.sh                 # Installer / uninstaller
├── screen-recorder.desktop    # XDG desktop entry
└── app/
    ├── audio.py               # Audio device enumeration (pactl / pw-cli)
    ├── portal.py              # xdg-desktop-portal ScreenCast + GStreamer pipeline
    ├── recording_service.py   # GStreamer subprocess lifecycle
    ├── settings.py            # Persistent config via QSettings
    ├── utils.py               # Timestamped filename helper
    └── ui/
        ├── main_window.py     # Main window, state machine, error handling
        └── settings_dialog.py # Output directory picker
```

---

## Troubleshooting

**No audio captured**  
```bash
sudo apt install pipewire-pulse
systemctl --user restart pipewire pipewire-pulse
```

**Screen picker doesn't appear**  
```bash
sudo apt install xdg-desktop-portal xdg-desktop-portal-gnome
systemctl --user restart xdg-desktop-portal
```

**`screen-recorder: command not found`**  
Add `~/.local/bin` to PATH (see above) and restart your terminal.