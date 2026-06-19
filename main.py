"""Screen Recorder — entry point."""

import logging
import sys

from PyQt6.QtWidgets import QApplication

from app.ui.main_window import MainWindow


def main() -> None:
    # Setup basic logging to stdout
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    logger = logging.getLogger(__name__)
    logger.info("Initializing application...")

    app = QApplication(sys.argv)
    app.setApplicationName("Screen Recorder")
    app.setOrganizationName("ScreenRecorder")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()