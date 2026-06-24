"""Main application window."""

import logging
import os
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QMessageBox,
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont

from app.recording_service import RecordingService, RecordingError
from app.portal import (
    ScreenCastPortal, PipeWireStream, PortalError,
    build_gst_pipeline, SOURCE_MONITOR, CURSOR_EMBEDDED,
)
from app.utils import timestamped_output_path
from app.settings import AppSettings
from app.ui.settings_dialog import SettingsDialog
from app.audio import default_microphone, default_system_audio

logger = logging.getLogger(__name__)


class RecorderState(Enum):
    IDLE = auto()
    RECORDING = auto()


class MainWindow(QMainWindow):
    """Primary window for the screen recorder application."""

    WINDOW_TITLE = "Screen Recorder"
    MIN_WIDTH = 400
    MIN_HEIGHT = 300

    # How often to poll for unexpected FFmpeg death while recording (ms)
    _HEALTH_CHECK_MS = 3000

    def __init__(self) -> None:
        super().__init__()
        logger.debug("Creating main window.")
        self._state = RecorderState.IDLE
        self._service = RecordingService()
        self._portal: Optional[ScreenCastPortal] = None
        self._stream: Optional[PipeWireStream] = None
        self._record_start: Optional[datetime] = None
        self._settings = AppSettings()

        # Elapsed-time ticker (1 s)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_tick)

        # Health-check: detect unexpected FFmpeg crash
        self._health_timer = QTimer(self)
        self._health_timer.setInterval(self._HEALTH_CHECK_MS)
        self._health_timer.timeout.connect(self._on_health_check)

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
        root.setSpacing(16)

        title = QLabel("Screen Recorder")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(title)

        self._status_label = QLabel("Ready")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._status_label)

        self._elapsed_label = QLabel("")
        elapsed_font = QFont("Monospace")
        elapsed_font.setPointSize(20)
        self._elapsed_label.setFont(elapsed_font)
        self._elapsed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._elapsed_label)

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

        settings_btn = QPushButton("⚙  Settings")
        settings_btn.setFlat(True)
        settings_btn.clicked.connect(self._on_settings)
        root.addWidget(settings_btn, alignment=Qt.AlignmentFlag.AlignRight)

    # --------------------------------------------------------- state machine

    def _apply_state(self) -> None:
        recording = self._state == RecorderState.RECORDING
        logger.debug("Applying recorder state: %s", self._state.name)
        self._start_btn.setEnabled(not recording)
        self._stop_btn.setEnabled(recording)
        self._status_label.setText("🔴 Recording…" if recording else "Ready")

        if recording:
            self._elapsed_label.setText("00:00:00")
            self._timer.start()
            self._health_timer.start()
        else:
            self._timer.stop()
            self._health_timer.stop()
            self._elapsed_label.setText("")

    # ------------------------------------------------------------ timers

    def _on_tick(self) -> None:
        if self._record_start is None:
            return
        elapsed = int((datetime.now() - self._record_start).total_seconds())
        h, rem = divmod(elapsed, 3600)
        m, s   = divmod(rem, 60)
        self._elapsed_label.setText(f"{h:02d}:{m:02d}:{s:02d}")

    def _on_health_check(self) -> None:
        """Detect if FFmpeg died unexpectedly mid-recording."""
        if self._state != RecorderState.RECORDING:
            return
        if not self._service.is_recording:
            logger.error("FFmpeg process died unexpectedly.")
            self._cleanup_portal()
            self._record_start = None
            self._state = RecorderState.IDLE
            self._apply_state()
            _show_error(
                self,
                "Recording Stopped",
                "The recording process ended unexpectedly.\n\n"
                "This may be caused by insufficient disk space, a codec error, "
                "or the PipeWire stream being interrupted.\n\n"
                "Check available disk space and try again.",
            )

    # ------------------------------------------------------------ handlers

    def _on_start(self) -> None:
        logger.info("Start recording requested.")

        # 0. Pre-flight checks
        try:
            _check_gstreamer()
            _check_output_dir(self._settings.output_dir)
        except EnvironmentError as exc:
            logger.exception("Pre-flight check failed.")
            _show_error(self, "Cannot Start Recording", str(exc))
            return
        logger.info("Pre-flight checks passed.")

        # 1. Negotiate portal / PipeWire stream
        self._status_label.setText("Waiting for screen picker…")
        self._start_btn.setEnabled(False)

        try:
            logger.info("Requesting ScreenCast portal stream.")
            self._portal = ScreenCastPortal()
            self._stream = self._portal.request_stream(
                source_type=SOURCE_MONITOR,
                cursor_mode=CURSOR_EMBEDDED,
            )
        except PortalError as exc:
            logger.exception("ScreenCast portal request failed.")
            _show_error(self, "Screen Capture Error", _portal_message(exc))
            self._status_label.setText("Ready")
            self._start_btn.setEnabled(True)
            return

        # 2. Detect audio devices (non-fatal if missing)
        logger.info("Detecting audio devices.")
        mic      = default_microphone()
        sysaudio = default_system_audio()

        if not mic:
            logger.warning("No microphone found — recording without mic.")
        if not sysaudio:
            logger.warning("No system audio monitor found.")
        if mic:
            logger.info("Using microphone: %s (%s)", mic.name, mic.description)
        if sysaudio:
            logger.info("Using system audio monitor: %s (%s)", sysaudio.name, sysaudio.description)

        # 3. Build + launch GStreamer pipeline
        output   = timestamped_output_path(self._settings.output_dir)
        logger.info("Recording output path: %s", output)
        gst_cmd  = build_gst_pipeline(
            self._stream,
            output_path=str(output),
            mic_device=mic.name if mic else "",
            sys_device=sysaudio.name if sysaudio else "",
        )
        logger.debug("GST cmd: %s", " ".join(gst_cmd))

        try:
            self._service.start(output, gst_cmd)
        except RecordingError as exc:
            logger.exception("Recording process failed to start.")
            _show_error(self, "Recording Error", _recording_message(exc))
            self._cleanup_portal()
            self._status_label.setText("Ready")
            self._start_btn.setEnabled(True)
            return

        self._record_start = datetime.now()
        self._state = RecorderState.RECORDING
        self._apply_state()
        logger.info("Recording started.")

    def _on_settings(self) -> None:
        logger.info("Settings requested.")
        dlg = SettingsDialog(self._settings, parent=self)
        dlg.exec()
        logger.debug("Settings dialog closed.")

    def _on_stop(self) -> None:
        logger.info("Stop recording requested.")
        try:
            self._service.stop()
        except RecordingError as exc:
            logger.exception("Failed to stop recording.")
            _show_error(self, "Stop Error", str(exc))
            return
        finally:
            self._cleanup_portal()

        self._record_start = None
        self._state = RecorderState.IDLE
        self._apply_state()
        logger.info("Recording stopped.")

    # --------------------------------------------------------- helpers

    def _cleanup_portal(self) -> None:
        if self._portal and self._stream:
            logger.debug("Cleaning up portal session: %s", self._stream.session_path)
            self._portal.close_session(self._stream.session_path)
        self._portal = None
        self._stream = None

    def closeEvent(self, event) -> None:  # type: ignore[override]
        logger.info("Main window close requested.")
        if self._service.is_recording:
            try:
                self._service.stop()
            except RecordingError:
                logger.exception("Failed to stop recording during close.")
        self._cleanup_portal()
        super().closeEvent(event)


# ------------------------------------------------------------------ pre-flight checks

def _check_gstreamer() -> None:
    """Raise EnvironmentError if gst-launch-1.0 or pipewiresrc are missing."""
    import shutil
    logger.debug("Checking for gst-launch-1.0.")
    if not shutil.which("gst-launch-1.0"):
        raise EnvironmentError(
            "GStreamer is not installed.\n\n"
            "Install it with:\n"
            "    sudo apt install gstreamer1.0-tools gstreamer1.0-pipewire "
            "gstreamer1.0-plugins-good gstreamer1.0-libav"
        )


def _check_output_dir(path: Path) -> None:
    """Raise EnvironmentError if output directory is not writable."""
    logger.debug("Checking output directory: %s", path)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise EnvironmentError(
            f"Cannot create output directory:\n{path}\n\n{exc}"
        ) from exc

    if not os.access(path, os.W_OK):
        raise EnvironmentError(
            f"Output directory is not writable:\n{path}\n\n"
            "Check permissions or choose a different directory in Settings."
        )


# ------------------------------------------------------------------ user-friendly messages

def _portal_message(exc: PortalError) -> str:
    msg = str(exc)
    if "cancelled" in msg.lower() or "response=1" in msg:
        return "Screen capture was cancelled.\n\nClick Start Recording and select a screen in the system dialog."
    if "timed out" in msg.lower():
        return "Screen picker timed out.\n\nPlease select a screen within 60 seconds of clicking Start Recording."
    if "dbus" in msg.lower() or "not found" in msg.lower():
        return (
            "Could not connect to the screen capture portal.\n\n"
            "Make sure xdg-desktop-portal is running:\n"
            "    sudo apt install xdg-desktop-portal xdg-desktop-portal-gnome"
        )
    return f"Screen capture error:\n{msg}"


def _recording_message(exc: RecordingError) -> str:
    msg = str(exc)
    if "exited immediately" in msg.lower():
        # Extract the stderr from the message for display
        details = msg.split("\n", 1)[1].strip() if "\n" in msg else msg
        return (
            "The recording process failed to start.\n\n"
            "Possible causes:\n"
            "• Missing GStreamer plugin — run:\n"
            "  sudo apt install gstreamer1.0-plugins-ugly gstreamer1.0-libav\n"
            "• PipeWire stream not available\n"
            "• Output directory not writable\n\n"
            f"Details:\n{details}"
        )
    if "not found" in msg.lower():
        return (
            "GStreamer (gst-launch-1.0) is not installed.\n\n"
            "Install it:\n"
            "    sudo apt install gstreamer1.0-tools gstreamer1.0-pipewire "
            "gstreamer1.0-plugins-ugly gstreamer1.0-libav"
        )
    return f"Recording error:\n{msg}"


def _show_error(parent: QMainWindow, title: str, message: str) -> None:
    """Show a critical error dialog with word-wrapped message."""
    logger.error("Showing error dialog '%s': %s", title, message)
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Critical)
    box.setWindowTitle(title)
    box.setText(message)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    box.exec()
