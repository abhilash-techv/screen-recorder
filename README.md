# Screen Recorder

Lightweight screen recorder for Ubuntu 24.04 LTS (Wayland).

**Stack:** Python 3.12 · PyQt6 · FFmpeg · PipeWire · xdg-desktop-portal

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## System dependencies

```bash
sudo apt install ffmpeg pipewire xdg-desktop-portal xdg-desktop-portal-gnome
```