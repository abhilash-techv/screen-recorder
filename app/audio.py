"""
Audio helpers — device enumeration and FFmpeg input arg builders.

Supports microphone (Task 5) and system audio (Task 6).
Uses PipeWire-pulse compatibility layer (pactl) available on Ubuntu 24.04.
"""

import logging
import subprocess
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ data

@dataclass
class AudioDevice:
    """Represents a PulseAudio/PipeWire audio source or sink."""
    name: str        # pactl device name (use as FFmpeg device string)
    description: str # human-readable label for UI
    is_default: bool = False


# ------------------------------------------------------------------ enumeration

def list_microphones() -> list[AudioDevice]:
    """
    Return available microphone sources via pactl.

    Falls back to an empty list if pactl is unavailable (e.g. headless CI).
    """
    devices = _list_pa_devices("sources")
    microphones = [d for d in devices if not d.name.endswith(".monitor")]
    logger.debug("Detected %d microphone candidates.", len(microphones))
    return devices


def list_system_audio_monitors() -> list[AudioDevice]:
    """
    Return PipeWire monitor sources (system audio loopback).

    On PipeWire, every sink automatically has a matching '.monitor' source
    that captures all audio playing through that sink.
    """
    sources = _list_pa_devices("sources")
    monitors = [s for s in sources if s.name.endswith(".monitor")]
    logger.debug("Detected %d system audio monitor candidates.", len(monitors))
    return monitors


def default_microphone() -> Optional[AudioDevice]:
    """Return the default mic source, or None if unavailable."""
    devices = list_microphones()
    # Prefer explicitly flagged default; fall back to first non-monitor source
    for d in devices:
        if d.is_default and not d.name.endswith(".monitor"):
            logger.debug("Selected default microphone: %s", d.name)
            return d
    for d in devices:
        if not d.name.endswith(".monitor"):
            logger.debug("Selected first microphone fallback: %s", d.name)
            return d
    logger.debug("No microphone device selected.")
    return None


def default_system_audio() -> Optional[AudioDevice]:
    """Return the default system audio monitor, or None if unavailable."""
    monitors = list_system_audio_monitors()
    for d in monitors:
        if d.is_default:
            logger.debug("Selected default system audio monitor: %s", d.name)
            return d
    selected = monitors[0] if monitors else None
    if selected:
        logger.debug("Selected first system audio monitor fallback: %s", selected.name)
    else:
        logger.debug("No system audio monitor selected.")
    return selected


# ------------------------------------------------------------------ FFmpeg arg builders

def build_ffmpeg_mic_args(device: Optional[AudioDevice] = None) -> list[str]:
    """
    Return FFmpeg input args for microphone capture.

    Uses the PulseAudio/PipeWire-pulse backend (-f pulse).
    Passing 'default' as the device name selects the system default mic.

    Args:
        device: Specific AudioDevice to use, or None for system default.

    Returns:
        e.g. ["-f", "pulse", "-ac", "1", "-i", "alsa_input.pci-…"]
    """
    dev_name = device.name if device else "default"
    return [
        "-f", "pulse",
        "-ac", "1",          # mono mic — stereo rarely useful for voice
        "-ar", "44100",
        "-i", dev_name,
    ]


def build_ffmpeg_system_audio_args(device: Optional[AudioDevice] = None) -> list[str]:
    """
    Return FFmpeg input args for system audio (loopback monitor).

    Args:
        device: Specific monitor AudioDevice, or None for system default.

    Returns:
        e.g. ["-f", "pulse", "-ac", "2", "-i", "alsa_output.pci-….monitor"]
    """
    dev_name = device.name if device else "default.monitor"
    return [
        "-f", "pulse",
        "-ac", "2",          # stereo for system audio
        "-ar", "44100",
        "-i", dev_name,
    ]


# ------------------------------------------------------------------ internal

def _list_pa_devices(kind: str) -> list[AudioDevice]:
    """
    Parse `pactl list <kind>` output into AudioDevice list.

    kind: 'sources' or 'sinks'
    """
    try:
        logger.debug("Running pactl list %s.", kind)
        result = subprocess.run(
            ["pactl", "list", kind],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except FileNotFoundError:
        logger.warning("pactl not found — audio device enumeration unavailable.")
        return []
    except subprocess.TimeoutExpired:
        logger.warning("pactl timed out.")
        return []

    if result.returncode != 0:
        logger.warning("pactl list %s failed: %s", kind, result.stderr.strip())
        return []

    devices = _parse_pactl_output(result.stdout)
    logger.debug("pactl listed %d %s devices.", len(devices), kind)
    return devices


def _parse_pactl_output(output: str) -> list[AudioDevice]:
    """Parse pactl list sources/sinks text into AudioDevice objects."""
    devices: list[AudioDevice] = []
    current_name: Optional[str] = None
    current_desc: Optional[str] = None
    is_default_starred = False

    for line in output.splitlines():
        stripped = line.strip()

        # New device block starts with "Source #N" or "Sink #N"
        if stripped.startswith(("Source #", "Sink #")):
            if current_name:
                devices.append(AudioDevice(
                    name=current_name,
                    description=current_desc or current_name,
                    is_default=is_default_starred,
                ))
            current_name = None
            current_desc = None
            is_default_starred = False

        elif stripped.startswith("Name:"):
            current_name = stripped.split(":", 1)[1].strip()

        elif stripped.startswith("Description:"):
            current_desc = stripped.split(":", 1)[1].strip()

        # pactl marks default with a '*' on the State line in some versions;
        # more reliably: check if this block's Name matches `pactl info` default
        # (we do a simpler heuristic: description containing "Default")
        elif "* Default" in stripped or stripped.startswith("* "):
            is_default_starred = True

    # Flush last block
    if current_name:
        devices.append(AudioDevice(
            name=current_name,
            description=current_desc or current_name,
            is_default=is_default_starred,
        ))

    logger.debug("Found %d audio devices.", len(devices))
    return devices
