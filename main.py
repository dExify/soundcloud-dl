#!/usr/bin/env python3
"""
SoundCloud Downloader

Usage:
    python main.py              # launch the GUI
"""

import sys

from PyQt6.QtWidgets import QApplication

from app.gui.app import SoundCloudDownloaderApp

if __name__ == "__main__":
    qt_app = QApplication(sys.argv)
    window = SoundCloudDownloaderApp()
    window.show()
    sys.exit(qt_app.exec())
