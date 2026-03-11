"""
SoundCloud Downloader — main application window (PyQt6).
"""

import os
import queue
import threading
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app import downloader as core
from app.config import (
    AUTH_KEY_FILE,
    DEFAULT_DOWNLOADS_DIR,
    load_auth_key,
    load_config,
    load_failed_downloads,
    save_auth_key,
    save_config,
    save_failed_downloads,
)
from app.gui.widgets import CollapsibleSection, DownloadRow
from app.models import DownloadItem

_DARK_STYLE = """
QMainWindow, QWidget {
    background-color: #1a1a1a;
    color: #e0e0e0;
}
QTabWidget::pane {
    border: 1px solid #3a3a3a;
    background-color: #1e1e1e;
}
QTabBar::tab {
    background-color: #2a2a2a;
    color: #aaaaaa;
    padding: 8px 20px;
    border: 1px solid #3a3a3a;
    border-bottom: none;
}
QTabBar::tab:selected {
    background-color: #1e1e1e;
    color: #ffffff;
}
QTabBar::tab:hover:!selected {
    background-color: #333333;
}
QLineEdit {
    background-color: #2b2b2b;
    border: 1px solid #4a4a4a;
    border-radius: 4px;
    padding: 4px 8px;
    color: #e0e0e0;
    font-size: 13px;
    selection-background-color: #1f538d;
}
QLineEdit:focus { border-color: #1f538d; }
QPushButton {
    background-color: #1f538d;
    color: white;
    border-radius: 4px;
    padding: 4px 12px;
    font-size: 12px;
    min-height: 28px;
}
QPushButton:hover { background-color: #2565a8; }
QPushButton:pressed { background-color: #174070; }
QPushButton#muted {
    background-color: #3a3a3a;
}
QPushButton#muted:hover { background-color: #4a4a4a; }
QSpinBox {
    background-color: #2b2b2b;
    border: 1px solid #4a4a4a;
    border-radius: 4px;
    padding: 4px 8px;
    color: #e0e0e0;
    font-size: 13px;
}
QScrollArea { border: none; }
QScrollBar:vertical {
    background: #2a2a2a;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #555555;
    border-radius: 4px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QPlainTextEdit {
    background-color: #141414;
    border: 1px solid #3a3a3a;
    border-radius: 4px;
    color: #cccccc;
    font-family: "Courier New", monospace;
    font-size: 11px;
}
QLabel { background: transparent; }
"""


class SoundCloudDownloaderApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SoundCloud Downloader")
        self.resize(960, 700)
        self.setMinimumSize(780, 520)
        self.setStyleSheet(_DARK_STYLE)

        self.config_data = load_config()
        self.auth_key = load_auth_key()

        self.items: dict[str, DownloadItem] = {}
        self.rows: dict[str, DownloadRow] = {}

        self.work_queue: queue.Queue[str] = queue.Queue()
        self.result_queue: queue.Queue = queue.Queue()
        self._worker_running = True
        self._auth_visible = False

        self._build_ui()
        self._restore_failed_downloads()

        threading.Thread(target=self._worker, daemon=True).start()

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll)
        self._poll_timer.start(250)

    # UI construction

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(8)

        main_layout.addWidget(self._build_url_bar())

        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, stretch=1)

        self.tabs.addTab(self._build_downloads_tab(), "Downloads")
        self.tabs.addTab(self._build_settings_tab(), "Settings")
        self.tabs.addTab(self._build_log_tab(), "Log")

    def _build_url_bar(self) -> QFrame:
        bar = QFrame()
        bar.setStyleSheet("QFrame { background-color: #242424; border-radius: 6px; }")
        outer = QHBoxLayout(bar)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(6)

        self.url_entry = QLineEdit()
        self.url_entry.setPlaceholderText("Paste a SoundCloud track or playlist URL…")
        self.url_entry.setMinimumHeight(38)
        self.url_entry.returnPressed.connect(self._on_add)
        outer.addWidget(self.url_entry, stretch=1)

        add_btn = QPushButton("Add to Queue")
        add_btn.setFixedHeight(38)
        add_btn.setMinimumWidth(120)
        add_btn.clicked.connect(self._on_add)
        outer.addWidget(add_btn)

        paste_btn = QPushButton("Paste & Add")
        paste_btn.setFixedHeight(38)
        paste_btn.setMinimumWidth(100)
        paste_btn.clicked.connect(self._on_paste_add)
        outer.addWidget(paste_btn)

        return bar

    # Downloads tab

    def _build_downloads_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Toolbar
        toolbar = QFrame()
        toolbar.setStyleSheet("QFrame { background: transparent; }")
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(0, 0, 0, 0)
        tb_layout.setSpacing(6)

        self.status_lbl = QLabel("Ready")
        self.status_lbl.setStyleSheet("color: #aaaaaa; font-size: 12px;")
        tb_layout.addWidget(self.status_lbl, stretch=1)

        for label, slot in [
            ("Retry All Failed", self._retry_all),
            ("Clear Completed", self._clear_done),
            ("Save Failed List", self._manual_save_failed),
        ]:
            btn = QPushButton(label)
            btn.setFixedHeight(30)
            btn.clicked.connect(slot)
            tb_layout.addWidget(btn)

        layout.addWidget(toolbar)

        # Scroll area for download rows
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.queue_container = QWidget()
        self.queue_container.setStyleSheet("background-color: #1a1a1a;")
        self.queue_layout = QVBoxLayout(self.queue_container)
        self.queue_layout.setContentsMargins(4, 4, 4, 4)
        self.queue_layout.setSpacing(4)
        self.queue_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._placeholder = QLabel("No downloads yet — add a URL above.")
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._placeholder.setStyleSheet("color: #555555; font-size: 13px; padding: 40px;")
        self.queue_layout.addWidget(self._placeholder)
        self._placeholder_shown = True

        scroll.setWidget(self.queue_container)
        layout.addWidget(scroll, stretch=1)

        return tab

    # Settings tab

    def _build_settings_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # OAuth Token
        self._auth_section = CollapsibleSection(
            "OAuth Token",
            f"Your SoundCloud OAuth token — stored in  {AUTH_KEY_FILE}",
            toggleable=True,
            enabled=self.config_data.get("auth_enabled", True),
            on_text="Token will be sent with all yt-dlp requests — required for private tracks and higher quality streams.",
            off_text="No authentication — auth args omitted entirely. Only public tracks can be downloaded.",
        )
        auth_section = self._auth_section

        auth_row = QFrame()
        auth_row.setStyleSheet("background: transparent;")
        auth_layout = QHBoxLayout(auth_row)
        auth_layout.setContentsMargins(0, 0, 0, 0)
        auth_layout.setSpacing(6)

        self.auth_entry = QLineEdit()
        self.auth_entry.setEchoMode(QLineEdit.EchoMode.Password)
        self.auth_entry.setPlaceholderText("Paste token here…")
        self.auth_entry.setMinimumHeight(34)
        if self.auth_key:
            self.auth_entry.setText(self.auth_key)
        auth_layout.addWidget(self.auth_entry, stretch=1)

        show_btn = QPushButton("Show/Hide")
        show_btn.setFixedHeight(34)
        show_btn.setMinimumWidth(90)
        show_btn.clicked.connect(self._toggle_auth)
        auth_layout.addWidget(show_btn)

        save_tok_btn = QPushButton("Save Token")
        save_tok_btn.setFixedHeight(34)
        save_tok_btn.setMinimumWidth(100)
        save_tok_btn.clicked.connect(self._save_token)
        auth_layout.addWidget(save_tok_btn)

        auth_section.add_widget(auth_row)
        layout.addWidget(auth_section)

        # Output Directory
        dir_section = CollapsibleSection(
            "Output Directory",
            "Where downloaded AIFF files will be saved",
        )

        dir_row = QFrame()
        dir_row.setStyleSheet("background: transparent;")
        dir_layout = QHBoxLayout(dir_row)
        dir_layout.setContentsMargins(0, 0, 0, 0)
        dir_layout.setSpacing(6)

        self.dir_entry = QLineEdit()
        self.dir_entry.setMinimumHeight(34)
        self.dir_entry.setText(self.config_data.get("output_dir", os.path.expanduser("~")))
        dir_layout.addWidget(self.dir_entry, stretch=1)

        browse_btn = QPushButton("Browse…")
        browse_btn.setFixedHeight(34)
        browse_btn.setMinimumWidth(90)
        browse_btn.clicked.connect(self._browse_dir)
        dir_layout.addWidget(browse_btn)

        reset_btn = QPushButton("Reset")
        reset_btn.setObjectName("muted")
        reset_btn.setFixedHeight(34)
        reset_btn.setMinimumWidth(70)
        reset_btn.clicked.connect(self._reset_output_dir)
        dir_layout.addWidget(reset_btn)

        dir_section.add_widget(dir_row)
        layout.addWidget(dir_section)

        # Download Delay
        self._delay_section = CollapsibleSection(
            "Download Delay",
            "Seconds to wait between downloads — reduces rate-limiting by SoundCloud",
            toggleable=True,
            enabled=self.config_data.get("download_delay_enabled", True),
            on_text="A pause is inserted between consecutive downloads to reduce the risk of rate limiting.",
            off_text="No delay — downloads start back-to-back. May trigger temporary blocks on large playlists.",
        )
        delay_section = self._delay_section

        delay_row = QFrame()
        delay_row.setStyleSheet("background: transparent;")
        delay_layout = QHBoxLayout(delay_row)
        delay_layout.setContentsMargins(0, 0, 0, 0)
        delay_layout.setSpacing(6)
        delay_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)

        minus_btn = QPushButton("−")
        minus_btn.setFixedSize(34, 34)
        minus_btn.clicked.connect(lambda: self._nudge_delay(-1))
        delay_layout.addWidget(minus_btn)

        self.delay_spin = QSpinBox()
        self.delay_spin.setMinimum(0)
        self.delay_spin.setMaximum(300)
        self.delay_spin.setValue(self.config_data.get("download_delay", 5))
        self.delay_spin.setFixedSize(64, 34)
        self.delay_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        delay_layout.addWidget(self.delay_spin)

        plus_btn = QPushButton("+")
        plus_btn.setFixedSize(34, 34)
        plus_btn.clicked.connect(lambda: self._nudge_delay(1))
        delay_layout.addWidget(plus_btn)

        delay_layout.addWidget(QLabel("seconds"))

        delay_section.add_widget(delay_row)
        layout.addWidget(delay_section)

        # Request Throttle
        self._sleep_section = CollapsibleSection(
            "Request Throttle",
            "Seconds yt-dlp waits between API requests — keeps traffic under SoundCloud's rate limit (~600 req/hour)",
            toggleable=True,
            enabled=self.config_data.get("sleep_requests_enabled", True),
            on_text="yt-dlp will pause between API calls — helps stay within SoundCloud's ~600 requests/hour limit.",
            off_text="No throttling — API requests are sent immediately. Risk of hitting rate limits on large playlists.",
        )
        sleep_section = self._sleep_section

        sleep_row = QFrame()
        sleep_row.setStyleSheet("background: transparent;")
        sleep_layout = QHBoxLayout(sleep_row)
        sleep_layout.setContentsMargins(0, 0, 0, 0)
        sleep_layout.setSpacing(6)
        sleep_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)

        sleep_minus = QPushButton("−")
        sleep_minus.setFixedSize(34, 34)
        sleep_minus.clicked.connect(lambda: self._nudge_sleep(-1))
        sleep_layout.addWidget(sleep_minus)

        self.sleep_spin = QSpinBox()
        self.sleep_spin.setMinimum(0)
        self.sleep_spin.setMaximum(60)
        self.sleep_spin.setValue(self.config_data.get("sleep_requests", 6))
        self.sleep_spin.setFixedSize(64, 34)
        self.sleep_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sleep_layout.addWidget(self.sleep_spin)

        sleep_plus = QPushButton("+")
        sleep_plus.setFixedSize(34, 34)
        sleep_plus.clicked.connect(lambda: self._nudge_sleep(1))
        sleep_layout.addWidget(sleep_plus)

        sleep_layout.addWidget(QLabel("seconds"))

        sleep_section.add_widget(sleep_row)
        layout.addWidget(sleep_section)

        # Save button
        save_btn = QPushButton("Save Settings")
        save_btn.setFixedHeight(36)
        save_btn.setMinimumWidth(140)
        save_btn.clicked.connect(self._save_settings)
        spacer_frame = QFrame()
        spacer_frame.setStyleSheet("background: transparent;")
        sv_layout = QHBoxLayout(spacer_frame)
        sv_layout.setContentsMargins(0, 20, 0, 8)
        sv_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        sv_layout.addWidget(save_btn)
        layout.addWidget(spacer_frame)

        layout.addStretch()
        return tab

    # Log tab

    def _build_log_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        toolbar = QFrame()
        toolbar.setStyleSheet("background: transparent;")
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(0, 0, 0, 0)
        tb_layout.setSpacing(6)
        tb_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setFixedHeight(30)
        refresh_btn.setMinimumWidth(80)
        refresh_btn.clicked.connect(self._refresh_log)
        tb_layout.addWidget(refresh_btn)

        clear_btn = QPushButton("Clear Log")
        clear_btn.setFixedHeight(30)
        clear_btn.setMinimumWidth(80)
        clear_btn.clicked.connect(self._clear_log)
        tb_layout.addWidget(clear_btn)

        layout.addWidget(toolbar)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        layout.addWidget(self.log_box, stretch=1)

        self._refresh_log()
        return tab

    # Item management

    def _register_item(self, item: DownloadItem, enqueue: bool = True) -> None:
        if self._placeholder_shown:
            self._placeholder.setVisible(False)
            self._placeholder_shown = False

        self.items[item.id] = item

        row_widget = DownloadRow(self.queue_container, item, on_retry=self._retry_item)
        self.queue_layout.addWidget(row_widget)
        self.rows[item.id] = row_widget

        if enqueue:
            self.work_queue.put(item.id)

    def _refresh_row(self, item_id: str) -> None:
        row = self.rows.get(item_id)
        if row:
            row.refresh()

    # Persistence

    def _restore_failed_downloads(self) -> None:
        for d in load_failed_downloads():
            item = DownloadItem.from_dict(d)
            item.status = "failed"
            self._register_item(item, enqueue=False)

    def _persist_failed(self) -> None:
        failed = [i for i in self.items.values() if i.status == "failed"]
        save_failed_downloads(failed)

    # URL handling

    def _on_add(self) -> None:
        url = self.url_entry.text().strip()
        if not url:
            return
        self.url_entry.clear()
        self._enqueue_url(url)

    def _on_paste_add(self) -> None:
        clipboard = QApplication.clipboard()
        url = clipboard.text().strip() if clipboard else ""
        if url:
            self._enqueue_url(url)
        else:
            QMessageBox.warning(self, "Clipboard", "Nothing readable in clipboard.")

    def _enqueue_url(self, url: str) -> None:
        if not self.auth_key:
            QMessageBox.warning(
                self,
                "Auth Token Missing",
                f"Please set your OAuth token in the Settings tab.\n"
                f"It will be saved to  {AUTH_KEY_FILE}.",
            )
            self.tabs.setCurrentIndex(1)
            return

        url = core.clean_url(url)
        if core.is_playlist_url(url):
            self.status_lbl.setText("Fetching playlist…")
            threading.Thread(
                target=self._fetch_playlist, args=(url,), daemon=True
            ).start()
        else:
            self._register_item(DownloadItem(url))

    def _fetch_playlist(self, url: str) -> None:
        tracks, name = core.get_playlist_tracks(url)
        if not tracks:
            self.result_queue.put(("msg_error", f"No tracks found in playlist:\n{url}"))
            return
        subfolder = core.sanitize(name) or core.sanitize(url.rstrip("/").split("/")[-1])
        items = [DownloadItem(t, subfolder=subfolder) for t in tracks]
        self.result_queue.put(("playlist_ready", items, name))

    # Download worker

    def _worker(self) -> None:
        while self._worker_running:
            try:
                item_id = self.work_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            item = self.items.get(item_id)
            if not item or item.status == "success":
                self.work_queue.task_done()
                continue

            self.result_queue.put(("update", item_id, "downloading", "Downloading audio…"))

            cfg = self.config_data
            base_dir = cfg.get("output_dir", ".")
            log_file = cfg.get("log_file", "error.log")
            delay = cfg.get("download_delay", 5) if cfg.get("download_delay_enabled", True) else 0
            sleep_requests = cfg.get("sleep_requests", 6) if cfg.get("sleep_requests_enabled", True) else 0
            auth = self.auth_key if cfg.get("auth_enabled", True) else ""

            output_dir = os.path.join(base_dir, item.subfolder) if item.subfolder else base_dir
            os.makedirs(output_dir, exist_ok=True)

            def progress(msg: str, iid: str = item_id) -> None:
                status = "converting" if "convert" in msg.lower() else "downloading"
                self.result_queue.put(("update", iid, status, msg))

            ok, result = core.download_track(
                item.url, auth, output_dir, log_file,
                progress_callback=progress, sleep_requests=sleep_requests
            )

            if ok:
                self.result_queue.put(("success", item_id, result))
            else:
                self.result_queue.put(("failed", item_id, result))

            self.work_queue.task_done()

            if delay > 0 and not self.work_queue.empty():
                time.sleep(delay)

    # Result polling

    def _poll(self) -> None:
        for _ in range(10):
            try:
                self._dispatch(self.result_queue.get_nowait())
            except queue.Empty:
                break

    def _dispatch(self, msg: tuple) -> None:
        kind = msg[0]

        if kind == "update":
            _, iid, status, detail = msg
            item = self.items.get(iid)
            if item:
                item.status = status
                item.detail = detail
                self._refresh_row(iid)
                self.status_lbl.setText(f"{detail}  •  {item.name[:55]}")

        elif kind == "success":
            _, iid, path = msg
            item = self.items.get(iid)
            if item:
                item.status = "success"
                item.result_path = path
                item.name = os.path.basename(path).replace(".aiff", "")
                self._refresh_row(iid)
                self.status_lbl.setText(f"✓  {item.name}")

        elif kind == "failed":
            _, iid, error = msg
            item = self.items.get(iid)
            if item:
                item.status = "failed"
                item.error = error
                self._refresh_row(iid)
                self.status_lbl.setText(f"✗  Failed: {item.name[:50]}")
                self._persist_failed()

        elif kind == "playlist_ready":
            _, items, name = msg
            for item in items:
                self._register_item(item)
            self.status_lbl.setText(f"Added {len(items)} tracks from '{name}'")

        elif kind == "msg_error":
            _, text = msg
            QMessageBox.critical(self, "Error", text)

    # Download actions

    def _retry_item(self, item: DownloadItem) -> None:
        item.status = "pending"
        item.detail = "Queued"
        item.error = ""
        self._refresh_row(item.id)
        self.work_queue.put(item.id)

    def _retry_all(self) -> None:
        failed = [i for i in self.items.values() if i.status == "failed"]
        if not failed:
            QMessageBox.information(self, "Nothing to Retry", "No failed downloads.")
            return
        for item in failed:
            self._retry_item(item)
        self.status_lbl.setText(f"Retrying {len(failed)} download(s)…")

    def _clear_done(self) -> None:
        done_ids = [iid for iid, i in self.items.items() if i.status == "success"]
        for iid in done_ids:
            row = self.rows.pop(iid)
            self.queue_layout.removeWidget(row)
            row.deleteLater()
            del self.items[iid]

    def _manual_save_failed(self) -> None:
        self._persist_failed()
        count = sum(1 for i in self.items.values() if i.status == "failed")
        QMessageBox.information(
            self,
            "Saved",
            f"{count} failed download(s) saved to  failed_downloads.json.\n"
            "They will be restored automatically next time you open the app.",
        )

    # Settings actions

    def _toggle_auth(self) -> None:
        self._auth_visible = not self._auth_visible
        mode = QLineEdit.EchoMode.Normal if self._auth_visible else QLineEdit.EchoMode.Password
        self.auth_entry.setEchoMode(mode)

    def _save_token(self) -> None:
        key = self.auth_entry.text().strip()
        if not key:
            QMessageBox.warning(self, "Empty Token", "Token cannot be empty.")
            return
        save_auth_key(key)
        self.auth_key = key
        QMessageBox.information(self, "Saved", f"Token saved to  {AUTH_KEY_FILE}")

    def _browse_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            "Select Output Directory",
            self.config_data.get("output_dir", "."),
        )
        if path:
            self.dir_entry.setText(path)

    def _reset_output_dir(self) -> None:
        self.dir_entry.setText(DEFAULT_DOWNLOADS_DIR)

    def _nudge_delay(self, delta: int) -> None:
        self.delay_spin.setValue(max(0, self.delay_spin.value() + delta))

    def _nudge_sleep(self, delta: int) -> None:
        self.sleep_spin.setValue(max(0, self.sleep_spin.value() + delta))

    def _save_settings(self) -> None:
        self.config_data["auth_enabled"] = self._auth_section.is_enabled()
        self.config_data["download_delay"] = self.delay_spin.value()
        self.config_data["download_delay_enabled"] = self._delay_section.is_enabled()
        self.config_data["sleep_requests"] = self.sleep_spin.value()
        self.config_data["sleep_requests_enabled"] = self._sleep_section.is_enabled()
        self.config_data["output_dir"] = self.dir_entry.text().strip()
        save_config(self.config_data)
        QMessageBox.information(self, "Saved", "Settings saved.")

    # Log tab actions

    def _refresh_log(self) -> None:
        log_file = self.config_data.get("log_file", "error.log")
        if os.path.exists(log_file):
            with open(log_file) as f:
                content = f.read().strip()
            self.log_box.setPlainText(content or "(Log file is empty)")
        else:
            self.log_box.setPlainText("(No errors logged yet)")

    def _clear_log(self) -> None:
        log_file = self.config_data.get("log_file", "error.log")
        if os.path.exists(log_file):
            os.remove(log_file)
        self._refresh_log()

    # Lifecycle

    def closeEvent(self, event) -> None:
        self._worker_running = False
        self._poll_timer.stop()
        self._persist_failed()
        event.accept()
