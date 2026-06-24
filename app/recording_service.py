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
            logger.warning("Start requested while a recording is already active.")
            raise RecordingError("Recording already in progress.")

        output_path.parent.mkdir(parents=True, exist_ok=True)

        logger.info("Starting recorder for output: %s", output_path)
        logger.info("Starting recorder:\n  %s", " ".join(ffmpeg_args))

        # pass_fds ensures any PipeWire fd in the command stays open in the
        # child process (Python's default close_fds=True would close it).
        extra_fds = _extract_pipewire_fds(ffmpeg_args)

        try:
            self._process = subprocess.Popen(
                ffmpeg_args,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                start_new_session=True,  # isolate signal group
                pass_fds=extra_fds,
            )
        except FileNotFoundError as exc:
            logger.exception("Recorder executable was not found.")
            raise RecordingError(
                "Recorder not found. Install with:\n"
                "  sudo apt install gstreamer1.0-tools gstreamer1.0-pipewire"
            ) from exc
        except OSError as exc:
            logger.exception("Failed to launch recorder process.")
            raise RecordingError(f"Failed to launch recorder: {exc}") from exc

        logger.info("Recorder process launched with pid=%d.", self._process.pid)

        # Bail early if the process exits immediately (bad pipeline, missing plugin…)
        # Use 2 s — GStreamer needs more startup time than FFmpeg.
        try:
            self._process.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            pass  # still running — good
        else:
            stderr = self._read_stderr()
            return_code = self._process.returncode
            self._process = None
            logger.error("Recorder exited immediately with code %s. stderr: %s", return_code, stderr)
            raise RecordingError(f"Recorder exited immediately.\n{stderr}")

    def stop(self) -> None:
        """
        Gracefully stop FFmpeg by sending 'q' to stdin, then SIGTERM.

        Raises:
            RecordingError: If no recording is active.
        """
        if not self.is_recording:
            logger.warning("Stop requested with no active recording.")
            raise RecordingError("No recording in progress.")

        proc = self._process
        assert proc is not None

        logger.info("Stopping recorder (pid=%d)…", proc.pid)

        # Send SIGINT — both FFmpeg ('q') and gst-launch-1.0 ('-e' flag) handle
        # SIGINT by flushing buffers and finalizing the output file (EOS).
        try:
            proc.send_signal(signal.SIGINT)
        except OSError:
            pass

        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            logger.warning("Recorder did not exit in 8 s — sending SIGTERM.")
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                logger.error("Recorder still alive — sending SIGKILL.")
                proc.kill()
                proc.wait()

        self._process = None
        logger.info("Recorder stopped with code %s.", proc.returncode)

    # -------------------------------------------------------------- private

    def _read_stderr(self) -> str:
        if self._process is None:
            return ""
        try:
            raw = self._process.stderr.read()  # type: ignore[union-attr]
            return raw.decode(errors="replace").strip()
        except OSError:
            return ""


def _extract_pipewire_fds(args: list[str]) -> tuple[int, ...]:
    """
    Scan argv for fd=N tokens (GStreamer pipewiresrc) or fd:N (FFmpeg pipewire)
    and return the fd integers so Popen can keep them open in the child.
    """
    import re
    fds: list[int] = []
    for token in args:
        # GStreamer: fd=32
        m = re.fullmatch(r'fd=(\d+)', token)
        if m:
            fds.append(int(m.group(1)))
            continue
        # FFmpeg: fd:32?stream.node=...
        m = re.match(r'fd:(\d+)', token)
        if m:
            fds.append(int(m.group(1)))
    return tuple(fds)
