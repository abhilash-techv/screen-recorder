"""Main application window."""

from enum import Enum, auto
from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QMessageBox,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from app.recording_service import RecordingService, RecordingError
from app.portal import (
    ScreenCastPortal, PipeWireStream, PortalError,
    build_ffmpeg_screen_args, SOURCE_MONITOR, CURSOR_EMBEDDED,
)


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
        self._portal: Optional[ScreenCastPortal] = None
        self._stream: Optional[PipeWireStream] = None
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
        recording = self._state == RecorderState.RECORDING
        self._start_btn.setEnabled(not recording)
        self._stop_btn.setEnabled(recording)
        self._status_label.setText(
            "🔴 Recording…" if recording else "Ready"
        )

    # ------------------------------------------------------------ handlers

    def _on_start(self) -> None:
        # 1. Negotiate portal / PipeWire stream
        self._status_label.setText("Waiting for screen picker…")
        self._start_btn.setEnabled(False)

        try:
            self._portal = ScreenCastPortal()
            self._stream = self._portal.request_stream(
                source_type=SOURCE_MONITOR,
                cursor_mode=CURSOR_EMBEDDED,
            )
        except PortalError as exc:
            QMessageBox.critical(self, "Screen Capture Error", str(exc))
            self._status_label.setText("Ready")
            self._start_btn.setEnabled(True)
            return

        # 2. Build FFmpeg command
        output = Path.home() / "Videos" / "recording.mp4"

        ffmpeg_args = [
            "ffmpeg", "-y",
            # Screen via PipeWire
            *build_ffmpeg_screen_args(self._stream),
            # Encode
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            str(output),
        ]

        # 3. Launch FFmpeg
        try:
            self._service.start(output, ffmpeg_args)
        except RecordingError as exc:
            QMessageBox.critical(self, "Recording Error", str(exc))
            self._cleanup_portal()
            self._status_label.setText("Ready")
            self._start_btn.setEnabled(True)
            return

        self._state = RecorderState.RECORDING
        self._apply_state()

    def _on_stop(self) -> None:
        try:
            self._service.stop()
        except RecordingError as exc:
            QMessageBox.critical(self, "Recording Error", str(exc))
            return
        finally:
            self._cleanup_portal()

        self._state = RecorderState.IDLE
        self._apply_state()

    # --------------------------------------------------------- helpers

    def _cleanup_portal(self) -> None:
        """Close portal session and release PipeWire fd."""
        if self._portal and self._stream:
            self._portal.close_session(self._stream.session_path)
        self._portal = None
        self._stream = None

    # --------------------------------------------------------- window close

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self._service.is_recording:
            self._service.stop()
        self._cleanup_portal()
        super().closeEvent(event)