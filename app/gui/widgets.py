"""
PyQt6 widgets for the SoundCloud Downloader GUI.
"""

import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.models import DownloadItem


class DownloadRow(QFrame):
    """
    A single row in the download queue list.

    Displays status icon, track name, detail text, and an inline Retry button
    that appears only when the download has failed.
    """

    _ICON: dict[str, tuple[str, str]] = {
        "pending":     ("○", "#888888"),
        "downloading": ("⟳", "#3a9bd5"),
        "converting":  ("⟳", "#f0a030"),
        "success":     ("✓", "#2ecc71"),
        "failed":      ("✗", "#e74c3c"),
    }

    def __init__(self, parent, item: DownloadItem, on_retry):
        super().__init__(parent)
        self.item = item
        self.on_retry = on_retry

        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet("""
            DownloadRow {
                background-color: #2b2b2b;
                border-radius: 6px;
                border: 1px solid #3a3a3a;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        # Status icon
        self.icon_lbl = QLabel("○")
        self.icon_lbl.setFixedWidth(24)
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_lbl.setStyleSheet("font-size: 17px; background: transparent; border: none;")
        layout.addWidget(self.icon_lbl)

        # Name + detail text
        text_widget = QFrame()
        text_widget.setStyleSheet("background: transparent; border: none;")
        text_layout = QVBoxLayout(text_widget)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)

        self.name_lbl = QLabel(item.name)
        self.name_lbl.setStyleSheet("font-size: 12px; font-weight: bold; color: #ffffff; background: transparent; border: none;")
        self.name_lbl.setWordWrap(True)
        text_layout.addWidget(self.name_lbl)

        self.detail_lbl = QLabel(item.detail)
        self.detail_lbl.setStyleSheet("font-size: 11px; color: #888888; background: transparent; border: none;")
        self.detail_lbl.setWordWrap(True)
        text_layout.addWidget(self.detail_lbl)

        layout.addWidget(text_widget, stretch=1)

        # Retry button — shown only when status == "failed"
        self.retry_btn = QPushButton("Retry")
        self.retry_btn.setFixedSize(72, 28)
        self.retry_btn.setStyleSheet("""
            QPushButton {
                background-color: #1f538d;
                color: white;
                border-radius: 4px;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #2565a8; }
            QPushButton:pressed { background-color: #174070; }
        """)
        self.retry_btn.clicked.connect(lambda: self.on_retry(self.item))
        layout.addWidget(self.retry_btn)

        self.refresh()

    def refresh(self) -> None:
        """Re-read item state and update all visual elements."""
        item = self.item
        icon, color = self._ICON.get(item.status, ("○", "#888888"))
        self.icon_lbl.setText(icon)
        self.icon_lbl.setStyleSheet(f"font-size: 17px; color: {color}; background: transparent; border: none;")
        self.name_lbl.setText(item.name)

        if item.status == "success":
            detail = os.path.basename(item.result_path) if item.result_path else "Done"
        elif item.status == "failed":
            detail = f"Error: {item.error[:100]}" if item.error else "Failed"
        else:
            detail = item.detail

        self.detail_lbl.setText(detail)
        self.retry_btn.setVisible(item.status == "failed")


class CollapsibleSection(QWidget):
    """
    A settings section with a clickable collapse arrow, an optional pill-shaped
    On/Off toggle button, and a dynamic status label explaining the current effect.
    """

    _TOGGLE_ON = """
        QPushButton {
            background-color: #1f538d;
            color: #ffffff;
            border-radius: 10px;
            padding: 2px 10px;
            font-size: 11px;
            font-weight: bold;
            min-width: 68px;
            min-height: 22px;
            border: none;
        }
        QPushButton:hover { background-color: #2565a8; }
    """
    _TOGGLE_OFF = """
        QPushButton {
            background-color: #333333;
            color: #888888;
            border-radius: 10px;
            padding: 2px 10px;
            font-size: 11px;
            font-weight: bold;
            min-width: 68px;
            min-height: 22px;
            border: 1px solid #4a4a4a;
        }
        QPushButton:hover { background-color: #3d3d3d; color: #aaaaaa; }
    """

    def __init__(
        self,
        title: str,
        hint: str = "",
        toggleable: bool = False,
        enabled: bool = True,
        on_text: str = "",   # status label text when enabled
        off_text: str = "",  # status label text when disabled
        parent=None,
    ):
        super().__init__(parent)
        self._collapsed = False
        self._toggle_btn: QPushButton | None = None
        self._status_lbl: QLabel | None = None
        self._on_text = on_text
        self._off_text = off_text

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.setSpacing(0)

        # Header row
        header = QWidget()
        header.setStyleSheet(
            "background: transparent; border-bottom: 1px solid #3a3a3a;"
        )
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 4, 0, 4)
        header_layout.setSpacing(8)

        self._collapse_btn = QPushButton(f"▼  {title}")
        self._collapse_btn.setStyleSheet("""
            QPushButton {
                text-align: left;
                font-size: 13px;
                font-weight: bold;
                color: #e0e0e0;
                background: transparent;
                border: none;
                padding: 0;
                min-height: 24px;
            }
            QPushButton:hover { color: #ffffff; }
        """)
        self._collapse_btn.clicked.connect(self._toggle_collapse)
        header_layout.addWidget(self._collapse_btn, stretch=1)

        if toggleable:
            self._toggle_btn = QPushButton()
            self._toggle_btn.setCheckable(True)
            self._toggle_btn.setChecked(enabled)
            self._toggle_btn.setToolTip("Enable / disable this setting")
            self._toggle_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self._toggle_btn.toggled.connect(self._on_enabled_changed)
            self._update_toggle_appearance(enabled)
            header_layout.addWidget(self._toggle_btn)

        outer.addWidget(header)

        # Body
        self._body = QWidget()
        self._body.setStyleSheet("background: transparent;")
        body_layout = QVBoxLayout(self._body)
        body_layout.setContentsMargins(0, 6, 0, 6)
        body_layout.setSpacing(4)
        outer.addWidget(self._body)

        if hint:
            hint_lbl = QLabel(hint)
            hint_lbl.setStyleSheet(
                "font-size: 11px; color: #666666; padding-bottom: 2px;"
            )
            hint_lbl.setWordWrap(True)
            body_layout.addWidget(hint_lbl)

        if toggleable and (on_text or off_text):
            self._status_lbl = QLabel()
            self._status_lbl.setWordWrap(True)
            body_layout.addWidget(self._status_lbl)
            self._update_status_label(enabled)

        if toggleable:
            self._body.setEnabled(enabled)

    # Public API

    def add_widget(self, widget: QWidget) -> None:
        self._body.layout().addWidget(widget)

    def is_enabled(self) -> bool:
        """Return True if the section's toggle is on (or if not toggleable)."""
        return self._toggle_btn.isChecked() if self._toggle_btn else True

    def set_enabled(self, enabled: bool) -> None:
        """Programmatically set the toggle state."""
        if self._toggle_btn:
            self._toggle_btn.setChecked(enabled)

    # Internal

    def _update_toggle_appearance(self, checked: bool) -> None:
        if self._toggle_btn is None:
            return
        if checked:
            self._toggle_btn.setText("✓  Enabled")
            self._toggle_btn.setStyleSheet(self._TOGGLE_ON)
        else:
            self._toggle_btn.setText("✗  Disabled")
            self._toggle_btn.setStyleSheet(self._TOGGLE_OFF)

    def _update_status_label(self, checked: bool) -> None:
        if self._status_lbl is None:
            return
        if checked:
            self._status_lbl.setText(self._on_text)
            self._status_lbl.setStyleSheet(
                "font-size: 11px; color: #4a9eda; padding: 2px 0;"
            )
        else:
            self._status_lbl.setText(self._off_text)
            self._status_lbl.setStyleSheet(
                "font-size: 11px; color: #c0392b; padding: 2px 0;"
            )

    def _toggle_collapse(self) -> None:
        self._collapsed = not self._collapsed
        self._body.setVisible(not self._collapsed)
        label = self._collapse_btn.text()[3:]  # strip arrow + spaces
        self._collapse_btn.setText(
            f"{'▶' if self._collapsed else '▼'}  {label}"
        )

    def _on_enabled_changed(self, checked: bool) -> None:
        self._update_toggle_appearance(checked)
        self._update_status_label(checked)
        self._body.setEnabled(checked)
