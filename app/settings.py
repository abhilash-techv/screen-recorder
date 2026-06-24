"""Persistent application settings backed by QSettings."""

import logging
from pathlib import Path

from PyQt6.QtCore import QSettings

logger = logging.getLogger(__name__)

_ORG  = "ScreenRecorder"
_APP  = "ScreenRecorder"

# Keys
KEY_OUTPUT_DIR = "output/directory"


class AppSettings:
    """Thin wrapper around QSettings for type-safe access."""

    def __init__(self) -> None:
        self._qs = QSettings(_ORG, _APP)

    # ---------------------------------------------------------------- output dir

    @property
    def output_dir(self) -> Path:
        """Directory where recordings are saved. Defaults to ~/Videos."""
        raw = self._qs.value(KEY_OUTPUT_DIR, None)
        if raw:
            p = Path(str(raw))
            if p.is_dir():
                logger.debug("Using configured output directory: %s", p)
                return p
            logger.warning("Configured output directory is unavailable: %s", p)
        default = Path.home() / "Videos"
        default.mkdir(parents=True, exist_ok=True)
        logger.debug("Using default output directory: %s", default)
        return default

    @output_dir.setter
    def output_dir(self, path: Path) -> None:
        self._qs.setValue(KEY_OUTPUT_DIR, str(path))
        self._qs.sync()
        logger.info("Output directory set to: %s", path)
