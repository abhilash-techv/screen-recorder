"""Recording service — manages FFmpeg subprocess lifecycle."""

import logging
import os
import signal
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class RecordingError(Exception):
    """Raised when the recording service encounters a fatal error."""


class RecordingService:
    """
    Owns the FFmpeg subprocess for one recording session.

    Lifecycle:
        start() → [recording] → stop() → idle
    """

    def __init__(self) -> None:
        self._process: Optional[subprocess.Popen] = None  # type: ignore[type-arg]

    # -------------------------------------------------------------- public

    @property
    def is_recording(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self, output_path: Path, ffmpeg_args: list[str]) -> None:
        """
        Launch FFmpeg with caller-supplied args.

        Args:
            output_path: Destination file (parent dir must exist).
            ffmpeg_args: Full argv list starting with 'ffmpeg'.

        Raises:
            RecordingError: If already recording or FFmpeg fails to start.
        """
        if self.is_recording:
            raise RecordingError("Recording already in progress.")

        output_path.parent.mkdir(parents=True, exist_ok=True)

        logger.info("Starting FFmpeg: %s", " ".join(ffmpeg_args))

        try:
            self._process = subprocess.Popen(
                ffmpeg_args,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                start_new_session=True,  # isolate signal group
            )
        except FileNotFoundError as exc:
            raise RecordingError(
                "FFmpeg not found. Install with: sudo apt install ffmpeg"
            ) from exc
        except OSError as exc:
            raise RecordingError(f"Failed to launch FFmpeg: {exc}") from exc

        # Bail early if FFmpeg exits immediately (bad args, missing codec…)
        try:
            self._process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            pass  # still running — good
        else:
            stderr = self._read_stderr()
            self._process = None
            raise RecordingError(f"FFmpeg exited immediately.\n{stderr}")

    def stop(self) -> None:
        """
        Gracefully stop FFmpeg by sending 'q' to stdin, then SIGTERM.

        Raises:
            RecordingError: If no recording is active.
        """
        if not self.is_recording:
            raise RecordingError("No recording in progress.")

        proc = self._process
        assert proc is not None

        logger.info("Stopping FFmpeg (pid=%d)…", proc.pid)

        # FFmpeg quits cleanly on 'q\n' sent to stdin
        try:
            proc.stdin.write(b"q\n")  # type: ignore[union-attr]
            proc.stdin.flush()  # type: ignore[union-attr]
        except OSError:
            pass  # pipe may already be closed

        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            logger.warning("FFmpeg did not exit in 5 s — sending SIGTERM.")
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                logger.error("FFmpeg still alive — sending SIGKILL.")
                proc.kill()
                proc.wait()

        self._process = None
        logger.info("FFmpeg stopped.")

    # -------------------------------------------------------------- private

    def _read_stderr(self) -> str:
        if self._process is None:
            return ""
        try:
            raw = self._process.stderr.read()  # type: ignore[union-attr]
            return raw.decode(errors="replace").strip()
        except OSError:
            return ""