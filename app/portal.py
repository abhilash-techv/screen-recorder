"""
xdg-desktop-portal ScreenCast integration.

Negotiates a PipeWire screen-capture stream via the D-Bus ScreenCast portal
(org.freedesktop.portal.ScreenCast) and returns the PipeWire file-descriptor
and node ID that FFmpeg needs.

Reference:
  https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html
"""

import logging
import random
import string
from dataclasses import dataclass

import dbus
import dbus.mainloop.glib
from gi.repository import GLib

logger = logging.getLogger(__name__)

# Portal D-Bus constants
_PORTAL_BUS = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_PORTAL_SC   = "org.freedesktop.portal.ScreenCast"
_PORTAL_REQ  = "org.freedesktop.portal.Request"
_PORTAL_SES  = "org.freedesktop.portal.Session"

# ScreenCast source types
SOURCE_MONITOR = 1
SOURCE_WINDOW  = 2

# Cursor modes
CURSOR_HIDDEN   = 1
CURSOR_EMBEDDED = 2
CURSOR_METADATA = 4


@dataclass
class PipeWireStream:
    """Result of a successful portal negotiation."""
    fd: int            # PipeWire remote fd (pass to FFmpeg as fd:N)
    node_id: int       # PipeWire node id
    session_path: str  # D-Bus object path; close to release the capture


class PortalError(Exception):
    """Raised when portal negotiation fails."""


class ScreenCastPortal:
    """
    Synchronous wrapper around the xdg-desktop-portal ScreenCast interface.

    Usage:
        portal = ScreenCastPortal()
        stream = portal.request_stream()   # shows system picker dialog
        # pass stream.fd and stream.node_id to FFmpeg
        portal.close_session(stream.session_path)  # when done
    """

    _TIMEOUT_S = 60  # seconds to wait for user to pick a source

    def __init__(self) -> None:
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        self._bus = dbus.SessionBus()
        self._portal = self._bus.get_object(_PORTAL_BUS, _PORTAL_PATH)
        self._sc = dbus.Interface(self._portal, _PORTAL_SC)

    # ---------------------------------------------------------- public API

    def request_stream(
        self,
        source_type: int = SOURCE_MONITOR,
        cursor_mode: int = CURSOR_EMBEDDED,
    ) -> PipeWireStream:
        """
        Walk the full portal handshake and return a ready PipeWireStream.

        Raises:
            PortalError: On any step failure or user cancellation.
        """
        session_path = self._create_session()
        logger.info("Portal session: %s", session_path)

        self._select_sources(session_path, source_type, cursor_mode)
        logger.info("Sources selected.")

        node_id = self._start(session_path)
        logger.info("Stream started, node_id=%d", node_id)

        fd = self._open_pipewire_remote(session_path)
        logger.info("PipeWire fd=%d", fd)

        return PipeWireStream(fd=fd, node_id=node_id, session_path=session_path)

    def close_session(self, session_path: str) -> None:
        """Close the portal session, releasing the capture."""
        try:
            obj = self._bus.get_object(_PORTAL_BUS, session_path)
            iface = dbus.Interface(obj, _PORTAL_SES)
            iface.Close()
            logger.info("Portal session closed: %s", session_path)
        except dbus.DBusException as exc:
            logger.warning("Failed to close portal session: %s", exc)

    # ---------------------------------------------------------- handshake steps

    def _create_session(self) -> str:
        """Step 1 — CreateSession → returns session object path."""
        result: dict = {}
        loop = GLib.MainLoop()

        token = _make_token()
        session_token = _make_token()
        req_path = _request_path(self._bus.get_unique_name(), token)

        def _on_response(response: int, results: dict) -> None:
            if response != 0:
                result["error"] = f"CreateSession cancelled (response={response})"
            else:
                result["session_path"] = str(results["session_handle"])
            loop.quit()

        self._bus.add_signal_receiver(
            _on_response,
            signal_name="Response",
            dbus_interface=_PORTAL_REQ,
            path=req_path,
        )

        self._sc.CreateSession(
            {
                "handle_token": dbus.String(token, variant_level=1),
                "session_handle_token": dbus.String(session_token, variant_level=1),
            }
        )

        _run_loop_with_timeout(loop, self._TIMEOUT_S)

        if "error" in result:
            raise PortalError(result["error"])
        if "session_path" not in result:
            raise PortalError("CreateSession timed out.")
        return result["session_path"]

    def _select_sources(
        self,
        session_path: str,
        source_type: int,
        cursor_mode: int,
    ) -> None:
        """Step 2 — SelectSources (shows system picker dialog)."""
        result: dict = {}
        loop = GLib.MainLoop()

        token = _make_token()
        req_path = _request_path(self._bus.get_unique_name(), token)

        def _on_response(response: int, results: dict) -> None:
            if response != 0:
                result["error"] = f"SelectSources cancelled (response={response})"
            else:
                result["ok"] = True
            loop.quit()

        self._bus.add_signal_receiver(
            _on_response,
            signal_name="Response",
            dbus_interface=_PORTAL_REQ,
            path=req_path,
        )

        self._sc.SelectSources(
            session_path,
            {
                "handle_token": dbus.String(token, variant_level=1),
                "types": dbus.UInt32(source_type, variant_level=1),
                "multiple": dbus.Boolean(False, variant_level=1),
                "cursor_mode": dbus.UInt32(cursor_mode, variant_level=1),
            },
        )

        _run_loop_with_timeout(loop, self._TIMEOUT_S)

        if "error" in result:
            raise PortalError(result["error"])
        if "ok" not in result:
            raise PortalError("SelectSources timed out.")

    def _start(self, session_path: str) -> int:
        """Step 3 — Start (user confirms) → returns PipeWire node_id."""
        result: dict = {}
        loop = GLib.MainLoop()

        token = _make_token()
        req_path = _request_path(self._bus.get_unique_name(), token)

        def _on_response(response: int, results: dict) -> None:
            if response != 0:
                result["error"] = f"Start cancelled (response={response})"
            else:
                streams = results.get("streams", [])
                if not streams:
                    result["error"] = "No streams returned by portal."
                else:
                    node_id, _props = streams[0]
                    result["node_id"] = int(node_id)
            loop.quit()

        self._bus.add_signal_receiver(
            _on_response,
            signal_name="Response",
            dbus_interface=_PORTAL_REQ,
            path=req_path,
        )

        self._sc.Start(
            session_path,
            "",   # parent_window handle — empty = no parent
            {"handle_token": dbus.String(token, variant_level=1)},
        )

        _run_loop_with_timeout(loop, self._TIMEOUT_S)

        if "error" in result:
            raise PortalError(result["error"])
        if "node_id" not in result:
            raise PortalError("Start timed out.")
        return result["node_id"]

    def _open_pipewire_remote(self, session_path: str) -> int:
        """Step 4 — OpenPipeWireRemote → returns file descriptor integer."""
        try:
            fd_obj = self._sc.OpenPipeWireRemote(session_path, {})
            # dbus-python wraps fds in dbus.types.UnixFd; .take() returns int
            return fd_obj.take()
        except dbus.DBusException as exc:
            raise PortalError(f"OpenPipeWireRemote failed: {exc}") from exc


# ------------------------------------------------------------------ helpers

def _make_token(length: int = 16) -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=length))


def _request_path(sender: str, token: str) -> str:
    sender_part = sender.lstrip(":").replace(".", "_")
    return f"/org/freedesktop/portal/desktop/request/{sender_part}/{token}"


def _run_loop_with_timeout(loop: GLib.MainLoop, timeout_s: int) -> None:
    timed_out = {"value": False}

    def _cb() -> bool:
        timed_out["value"] = True
        logger.warning("Portal response loop timed out after %d seconds.", timeout_s)
        loop.quit()
        return False  # don't repeat

    source_id = GLib.timeout_add_seconds(timeout_s, _cb)
    loop.run()

    # If the loop exited via the signal (not timeout), cancel the pending timer
    if not timed_out["value"]:
        GLib.source_remove(source_id)


# ------------------------------------------------------------------ GStreamer pipeline builder

def build_gst_pipeline(
    stream: PipeWireStream,
    output_path: str,
    mic_device: str = "",
    sys_device: str = "",
) -> list[str]:
    """
    Build a gst-launch-1.0 command list (each token a separate argv element).

    Ubuntu 24.04 FFmpeg 6.1 omits the PipeWire demuxer; GStreamer with
    gstreamer1.0-pipewire is the correct capture backend.

    Required packages:
        sudo apt install gstreamer1.0-tools gstreamer1.0-pipewire \
            gstreamer1.0-plugins-good gstreamer1.0-plugins-ugly \
            gstreamer1.0-libav

    Pipeline topology (video-only example):
        pipewiresrc ! videoconvert ! x264enc ! h264parse ! mp4mux ! filesink

    Audio strategy:
        mic + sys  → audiomixer (two pulsesrc) → avenc_aac → mp4mux
        mic only / sys only → single pulsesrc → avenc_aac → mp4mux
        none       → video only
    """
    has_mic = bool(mic_device)
    has_sys = bool(sys_device)

    # gst-launch-1.0 accepts individual tokens; build as a list and join with
    # spaces into a single pipeline string (Popen receives it as one argument).
    parts: list[str] = []

    # ── video source ────────────────────────────────────────────────────────
    # No strict caps filter between pipewiresrc and videoconvert — let
    # GStreamer negotiate the format automatically. Caps filters can cause
    # "syntax error" if the negotiated caps don't exactly match.
    parts += [
        "pipewiresrc", f"fd={stream.fd}", f"path={stream.node_id}",
        "do-timestamp=true",
        "!", "videoconvert",
        "!", "video/x-raw,format=I420",
        "!", "x264enc", "tune=zerolatency", "speed-preset=ultrafast",
        "!", "video/x-h264,profile=baseline",
        "!", "h264parse",
        "!", "queue", "name=vqueue",
    ]

    # ── audio source(s) ─────────────────────────────────────────────────────
    # audiomixer sums inputs — use volume=0.5 on each pad to prevent clipping.
    # Keep mic as mono through its chain; audiomixer upmixes to stereo output.
    # Explicit output caps (stereo, 44100, F32LE) avoid format negotiation noise.
    if has_mic and has_sys:
        parts += [
            # Mixer output → encode → queue
            "audiomixer", "name=mix",
            "!", "audio/x-raw,channels=2,rate=44100,format=F32LE",
            "!", "audioconvert",
            "!", "avenc_aac", "bitrate=192000",
            "!", "aacparse",
            "!", "queue", "name=aqueue",
            # Mic branch: volume=0.5 element attenuates before mix to prevent clipping
            "pulsesrc", f"device={mic_device}",
            "!", "audioconvert",
            "!", "audioresample",
            "!", "audio/x-raw,channels=2,rate=44100,format=F32LE",
            "!", "volume", "volume=0.5",
            "!", "mix.",
            # System audio branch: volume=0.5
            "pulsesrc", f"device={sys_device}",
            "!", "audioconvert",
            "!", "audioresample",
            "!", "audio/x-raw,channels=2,rate=44100,format=F32LE",
            "!", "volume", "volume=0.5",
            "!", "mix.",
        ]
    elif has_mic:
        parts += [
            "pulsesrc", f"device={mic_device}",
            "!", "audioconvert",
            "!", "audioresample",
            "!", "audio/x-raw,channels=2,rate=44100,format=S16LE",
            "!", "avenc_aac", "bitrate=128000",
            "!", "aacparse",
            "!", "queue", "name=aqueue",
        ]
    elif has_sys:
        parts += [
            "pulsesrc", f"device={sys_device}",
            "!", "audioconvert",
            "!", "audioresample",
            "!", "audio/x-raw,channels=2,rate=44100,format=S16LE",
            "!", "avenc_aac", "bitrate=128000",
            "!", "aacparse",
            "!", "queue", "name=aqueue",
        ]

    # ── muxer + sink ────────────────────────────────────────────────────────
    parts += ["mp4mux", "name=mux", "!", "filesink", f"location={output_path}"]
    parts += ["vqueue.", "!", "mux.video_0"]
    if has_mic or has_sys:
        parts += ["aqueue.", "!", "mux.audio_0"]

    # Pass each token as a separate argv element — gst-launch-1.0 does NOT
    # accept the entire pipeline as one quoted string argument.
    return ["gst-launch-1.0", "-e"] + parts


# Keep for backward compat (unused but avoids import errors)
def build_ffmpeg_screen_args(stream: PipeWireStream) -> list[str]:
    return ["-f", "pipewire", "-i", f"fd:{stream.fd}?stream.node={stream.node_id}"]