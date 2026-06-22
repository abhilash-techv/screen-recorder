"""Shared utilities."""

from datetime import datetime
from pathlib import Path


def timestamped_output_path(output_dir: Path, prefix: str = "recording") -> Path:
    """
    Return a Path like ~/Videos/recording_2026-06-22_14-05-30.mp4.

    Args:
        output_dir: Directory where the file will be saved.
        prefix:     Filename prefix (default 'recording').
    """
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return output_dir / f"{prefix}_{stamp}.mp4"