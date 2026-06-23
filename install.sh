#!/usr/bin/env bash
# install.sh — Install Screen Recorder on Ubuntu 24.04 LTS (Wayland)
# Usage: bash install.sh

set -euo pipefail

APP_NAME="screen-recorder"
INSTALL_DIR="$HOME/.local/share/$APP_NAME"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"

# ── colours ──────────────────────────────────────────────────────────────────
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
info()  { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*" >&2; }

# ── system deps ───────────────────────────────────────────────────────────────
info "Installing system dependencies…"
sudo apt-get update -qq
sudo apt-get install -y \
    ffmpeg \
    gstreamer1.0-tools \
    gstreamer1.0-pipewire \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-ugly \
    gstreamer1.0-libav \
    pipewire \
    xdg-desktop-portal \
    xdg-desktop-portal-gnome \
    python3-dbus \
    python3-gi \
    python3-venv \
    python3-pip

# ── Python venv ───────────────────────────────────────────────────────────────
info "Creating Python virtual environment at $INSTALL_DIR …"
mkdir -p "$INSTALL_DIR"
cp -r . "$INSTALL_DIR/src"

python3 -m venv "$INSTALL_DIR/venv"
"$INSTALL_DIR/venv/bin/pip" install --upgrade pip -q

# dbus-python and PyGObject are best from system packages on Ubuntu;
# install PyQt6 from PyPI into the venv.
"$INSTALL_DIR/venv/bin/pip" install PyQt6>=6.6.0 -q

info "Python environment ready."

# ── launcher script ───────────────────────────────────────────────────────────
mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/$APP_NAME" << LAUNCHER
#!/usr/bin/env bash
# Auto-generated launcher for Screen Recorder
export PYTHONPATH="$INSTALL_DIR/src"
# Let the venv's Python find system dbus / gi via the host site-packages
export PYTHONPATH="\$PYTHONPATH:/usr/lib/python3/dist-packages"
exec "$INSTALL_DIR/venv/bin/python" "$INSTALL_DIR/src/main.py" "\$@"
LAUNCHER
chmod +x "$BIN_DIR/$APP_NAME"
info "Launcher written to $BIN_DIR/$APP_NAME"

# ── desktop entry ─────────────────────────────────────────────────────────────
mkdir -p "$DESKTOP_DIR"
sed "s|Exec=screen-recorder|Exec=$BIN_DIR/$APP_NAME|g" \
    "$INSTALL_DIR/src/screen-recorder.desktop" \
    > "$DESKTOP_DIR/$APP_NAME.desktop"
chmod +x "$DESKTOP_DIR/$APP_NAME.desktop"
update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
info "Desktop entry installed."

# ── PATH reminder ─────────────────────────────────────────────────────────────
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
    warn "$BIN_DIR is not in your PATH."
    warn "Add this to ~/.bashrc or ~/.profile:"
    warn "    export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

info "Installation complete."
info "Run:  screen-recorder"
info "Or launch from your application menu."