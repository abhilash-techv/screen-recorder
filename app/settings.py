"""Persistent application settings backed by QSettings."""

from pathlib import Path

from PyQt6.QtCore import QSettings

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
                return p
        default = Path.home() / "Videos"
        default.mkdir(parents=True, exist_ok=True)
        return default

    @output_dir.setter
    def output_dir(self, path: Path) -> None:
        self._qs.setValue(KEY_OUTPUT_DIR, str(path))
        self._qs.sync()