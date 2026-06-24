"""Screen Recorder — entry point."""

import logging
import sys

from PyQt6.QtWidgets import QApplication

from app.logging_config import configure_logging
from app.ui.main_window import MainWindow

logger = logging.getLogger(__name__)


def main() -> None:
    log_path = configure_logging()
    logger.info("Initializing application. Log file: %s", log_path)

    app = QApplication(sys.argv)
    app.setApplicationName("Screen Recorder")
    app.setOrganizationName("ScreenRecorder")

    window = MainWindow()
    window.show()
    logger.info("Main window shown.")

    exit_code = app.exec()
    logger.info("Application exited with code %s.", exit_code)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
