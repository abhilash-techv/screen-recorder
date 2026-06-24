"""
Audio helpers — device enumeration for PipeWire/PulseAudio.

Enumeration strategy (in order):
  1. pactl list sources  (pipewire-pulse / pulseaudio-utils)
  2. pw-cli list-objects (raw PipeWire fallback — always present on Ubuntu 24.04)

GStreamer pipeline uses pulsesrc with the device name from enumeration.
"""

import logging
import re
import subprocess
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class AudioDevice:
    """Represents a PipeWire/PulseAudio audio source."""
    name: str         # device name for pulsesrc device=<name>
    description: str  # human-readable label
    is_default: bool = False


# ------------------------------------------------------------------ public API

def list_microphones() -> list[AudioDevice]:
    """Return input sources (not monitors)."""
    return [d for d in _enumerate_sources() if not d.name.endswith(".monitor")]


def list_system_audio_monitors() -> list[AudioDevice]:
    """Return monitor sources (system audio loopback)."""
    return [d for d in _enumerate_sources() if d.name.endswith(".monitor")]


def default_microphone() -> Optional[AudioDevice]:
    mics = list_microphones()
    return next((d for d in mics if d.is_default), None) or (mics[0] if mics else None)


def default_system_audio() -> Optional[AudioDevice]:
    monitors = list_system_audio_monitors()
    return next((d for d in monitors if d.is_default), None) or (monitors[0] if monitors else None)


# ------------------------------------------------------------------ enumeration

def _enumerate_sources() -> list[AudioDevice]:
    """Try pactl first, fall back to pw-cli."""
    devices = _try_pactl()
    if devices:
        return devices
    devices = _try_pwcli()
    if devices:
        return devices
    logger.warning("No audio devices found via pactl or pw-cli.")
    return []


def _try_pactl() -> list[AudioDevice]:
    try:
        r = subprocess.run(
            ["pactl", "list", "sources"],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode == 0 and r.stdout.strip():
            devices = _parse_pactl_output(r.stdout)
            logger.info("Audio devices via pactl: %d found.", len(devices))
            return devices
    except FileNotFoundError:
        logger.debug("pactl not found.")
    except subprocess.TimeoutExpired:
        logger.warning("pactl timed out.")
    return []


def _try_pwcli() -> list[AudioDevice]:
    """
    Parse `pw-cli list-objects Node` to extract Audio/Source and Audio/Sink nodes.
    For each Audio/Sink we also synthesise a .monitor source.
    """
    try:
        r = subprocess.run(
            ["pw-cli", "list-objects", "Node"],
            capture_output=True, text=True, timeout=5,
        )
    except FileNotFoundError:
        logger.warning("pw-cli not found — cannot enumerate audio devices.")
        return []
    except subprocess.TimeoutExpired:
        logger.warning("pw-cli timed out.")
        return []

    if r.returncode != 0:
        logger.warning("pw-cli failed: %s", r.stderr.strip())
        return []

    devices = _parse_pwcli_output(r.stdout)
    logger.info("Audio devices via pw-cli: %d found.", len(devices))
    return devices


# ------------------------------------------------------------------ parsers

def _parse_pactl_output(output: str) -> list[AudioDevice]:
    devices: list[AudioDevice] = []
    cur_name: Optional[str] = None
    cur_desc: Optional[str] = None
    cur_default = False

    for line in output.splitlines():
        s = line.strip()
        if s.startswith("Source #"):
            if cur_name:
                devices.append(AudioDevice(cur_name, cur_desc or cur_name, cur_default))
            cur_name = cur_desc = None
            cur_default = False
        elif s.startswith("Name:"):
            cur_name = s.split(":", 1)[1].strip()
        elif s.startswith("Description:"):
            cur_desc = s.split(":", 1)[1].strip()
        elif s.startswith("* ") or "* Default" in s:
            cur_default = True

    if cur_name:
        devices.append(AudioDevice(cur_name, cur_desc or cur_name, cur_default))
    return devices


def _parse_pwcli_output(output: str) -> list[AudioDevice]:
    """
    Extract node.name, node.description, media.class from pw-cli output.
    Produces AudioDevice for Audio/Source nodes.
    Synthesises .monitor device for Audio/Sink nodes.
    """
    devices: list[AudioDevice] = []

    # Split into per-object blocks on "id N, type PipeWire:Interface:Node"
    blocks = re.split(r'id \d+, type PipeWire:Interface:Node', output)

    for block in blocks:
        name  = _pwcli_attr(block, "node.name")
        desc  = _pwcli_attr(block, "node.description")
        klass = _pwcli_attr(block, "media.class")

        if not name or not klass:
            continue

        if klass == "Audio/Source":
            devices.append(AudioDevice(
                name=name,
                description=desc or name,
            ))
        elif klass == "Audio/Sink":
            # Synthesise the monitor source for this sink
            devices.append(AudioDevice(
                name=f"{name}.monitor",
                description=f"{desc or name} (monitor)",
            ))

    return devices


def _pwcli_attr(block: str, key: str) -> Optional[str]:
    """Extract a quoted value for `key = "value"` from a pw-cli block."""
    m = re.search(rf'{re.escape(key)}\s*=\s*"([^"]*)"', block)
    return m.group(1) if m else None