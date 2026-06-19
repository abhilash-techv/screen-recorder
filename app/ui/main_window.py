"""Main application window."""

import logging
from enum import Enum, auto
from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QMessageBox,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from app.recording_service import RecordingService, RecordingError

logger = logging.getLogger(__name__)


class RecorderState(Enum):
    IDLE = auto()
    RECORDING = auto()


class MainWindow(QMainWindow):
    """Primary window for the screen recorder application."""

    WINDOW_TITLE = "Screen Recorder"
    MIN_WIDTH = 400
    MIN_HEIGHT = 300

    def __init__(self) -> None:
        super().__init__()
        self._state = RecorderState.IDLE
        self._service = RecordingService()
        self._setup_window()
        self._build_ui()
        self._apply_state()

    # ------------------------------------------------------------------ setup

    def _setup_window(self) -> None:
        self.setWindowTitle(self.WINDOW_TITLE)
        self.setMinimumSize(self.MIN_WIDTH, self.MIN_HEIGHT)
        self.resize(self.MIN_WIDTH, self.MIN_HEIGHT)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.setSpacing(24)

        # Title
        title = QLabel("Screen Recorder")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(title)

        # Status label
        self._status_label = QLabel("Ready")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._status_label)

        # Buttons row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self._start_btn = QPushButton("⏺  Start Recording")
        self._start_btn.setMinimumHeight(40)
        self._start_btn.clicked.connect(self._on_start)

        self._stop_btn = QPushButton("⏹  Stop Recording")
        self._stop_btn.setMinimumHeight(40)
        self._stop_btn.clicked.connect(self._on_stop)

        btn_row.addWidget(self._start_btn)
        btn_row.addWidget(self._stop_btn)
        root.addLayout(btn_row)

    # --------------------------------------------------------- state machine

    def _apply_state(self) -> None:
        """Sync UI to current RecorderState."""
        recording = self._state == RecorderState.RECORDING
        self._start_btn.setEnabled(not recording)
        self._stop_btn.setEnabled(recording)
        self._status_label.setText(
            "🔴 Recording…" if recording else "Ready"
        )

    # ------------------------------------------------------------ handlers

    def _on_start(self) -> None:
        output = Path.home() / "Videos" / "recording.mp4"
        logger.info("Requesting recording start. Output: %s", output)

        # Stub command — records silence to a null muxer so we can test
        # process lifecycle without screen capture (added in Task 4).
        ffmpeg_args = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", "3600",          # max 1 h; stop() cancels earlier
            "-c:a", "aac",
            str(output),
        ]

        try:
            self._service.start(output, ffmpeg_args)
        except RecordingError as exc:
            QMessageBox.critical(self, "Recording Error", str(exc))
            return

        self._state = RecorderState.RECORDING
        self._apply_state()

    def _on_stop(self) -> None:
        logger.info("Requesting recording stop.")
        try:
            self._service.stop()
        except RecordingError as exc:
            QMessageBox.critical(self, "Recording Error", str(exc))
            return

        self._state = RecorderState.IDLE
        self._apply_state()

    # --------------------------------------------------------- window close

    def closeEvent(self, event) -> None:  # type: ignore[override]
        """Ensure FFmpeg is stopped before the window closes."""
        if self._service.is_recording:
            logger.info("Window closing; stopping active recording.")
            self._service.stop()
        super().closeEvent(event)