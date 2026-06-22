"""Settings dialog — output directory picker."""

from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton,
    QFileDialog, QDialogButtonBox,
)
from PyQt6.QtCore import Qt

from app.settings import AppSettings


class SettingsDialog(QDialog):
    """Modal dialog for editing application settings."""

    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("Settings")
        self.setMinimumWidth(420)
        self.setModal(True)
        self._build_ui()

    # ---------------------------------------------------------------- UI

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(12)

        # --- Output directory row ---
        root.addWidget(QLabel("Output directory:"))

        dir_row = QHBoxLayout()
        self._dir_edit = QLineEdit(str(self._settings.output_dir))
        self._dir_edit.setReadOnly(True)
        self._dir_edit.setMinimumWidth(280)

        browse_btn = QPushButton("Browse…")
        browse_btn.clicked.connect(self._on_browse)

        dir_row.addWidget(self._dir_edit)
        dir_row.addWidget(browse_btn)
        root.addLayout(dir_row)

        # --- OK / Cancel ---
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    # ---------------------------------------------------------------- slots

    def _on_browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Select output directory",
            self._dir_edit.text(),
        )
        if chosen:
            self._dir_edit.setText(chosen)

    def _on_accept(self) -> None:
        chosen = Path(self._dir_edit.text())
        if not chosen.exists():
            try:
                chosen.mkdir(parents=True)
            except OSError:
                pass  # error surfaced later when recording tries to write
        self._settings.output_dir = chosen
        self.accept()