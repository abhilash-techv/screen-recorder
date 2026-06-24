"""Shared utilities."""

import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def timestamped_output_path(output_dir: Path, prefix: str = "recording") -> Path:
    """
    Return a Path like ~/Videos/recording_2026-06-22_14-05-30.mp4.

    Args:
        output_dir: Directory where the file will be saved.
        prefix:     Filename prefix (default 'recording').
    """
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    path = output_dir / f"{prefix}_{stamp}.mp4"
    logger.debug("Generated timestamped output path: %s", path)
    return path
