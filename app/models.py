"""
Data model for a single download queue item.
"""

import uuid
from datetime import datetime
from urllib.parse import urlparse


def url_display_name(url: str) -> str:
    """Derive a readable title from a SoundCloud URL slug."""
    path = urlparse(url).path.rstrip("/")
    segment = path.split("/")[-1] if path else url
    return segment.replace("-", " ").title()


class DownloadItem:
    """Represents one track in the download queue."""

    # All valid status values
    STATUSES = ("pending", "downloading", "converting", "success", "failed")

    def __init__(self, url: str, name: str = None, subfolder: str = ""):
        self.id = str(uuid.uuid4())
        self.url = url
        self.name = name or url_display_name(url)
        self.subfolder: str = subfolder   # non-empty for playlist tracks
        self.status: str = "pending"
        self.detail: str = "Queued"
        self.error: str = ""
        self.result_path: str = ""
        self.added_at: str = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "url": self.url,
            "name": self.name,
            "subfolder": self.subfolder,
            "status": self.status,
            "error": self.error,
            "result_path": self.result_path,
            "added_at": self.added_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "DownloadItem":
        item = cls(d["url"], d.get("name"), d.get("subfolder", ""))
        item.id = d.get("id", item.id)
        item.status = d.get("status", "failed")
        item.error = d.get("error", "")
        item.result_path = d.get("result_path", "")
        item.added_at = d.get("added_at", item.added_at)
        return item
