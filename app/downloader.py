"""
Core SoundCloud download logic: metadata fetching, audio download, AIFF conversion.
Can also be run directly as a CLI:  python -m app.downloader <url>
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from urllib.parse import urlparse, urlunparse

from mutagen.aiff import AIFF
from mutagen.id3 import APIC

from app.config import AUTH_KEY_FILE, DEFAULT_DOWNLOADS_DIR, LOG_FILE, load_auth_key


# Logging

def log_error(message: str, log_file: str = None) -> None:
    """Append a timestamped error line to the log file."""
    log_file = log_file or LOG_FILE
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(log_file, "a") as f:
        f.write(f"[{timestamp}] {message}\n")


# URL utilities

def clean_url(url: str) -> str:
    """Strip query string and fragment from a URL."""
    parsed = urlparse(url)
    return urlunparse(parsed._replace(query="", fragment=""))


def is_playlist_url(url: str) -> bool:
    return bool(re.match(r"https://soundcloud\.com/[^/]+/sets/[^/]+", url))


# Filename helpers

def parse_title(full_title: str) -> dict:
    """Split an 'Album - Artist - Title' style string into components."""
    parts = [p.strip() for p in full_title.split("-")]
    if len(parts) >= 3:
        return {"album": parts[0], "artist": parts[1], "title": parts[2]}
    if len(parts) == 2:
        return {"album": "", "artist": parts[0], "title": parts[1]}
    return {"album": "", "artist": "", "title": full_title}


def sanitize(text: str) -> str:
    """Remove characters that are unsafe for filenames."""
    return re.sub(r"[^a-zA-Z0-9 \-_\.]", "", text)


# SoundCloud API

def get_playlist_tracks(playlist_url: str) -> tuple[list[str], str]:
    """Return (list_of_track_urls, playlist_title) for a SoundCloud playlist URL."""
    playlist_url = clean_url(playlist_url)
    try:
        result = subprocess.run(
            ["yt-dlp", "--no-warnings", "--flat-playlist", "-J", playlist_url],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(result.stdout)
        tracks = [clean_url(entry["url"]) for entry in data.get("entries", [])]
        return tracks, data.get("title", "Playlist")
    except Exception as e:
        log_error(f"Error fetching playlist: {e}")
        return [], "Playlist"


def get_track_metadata(track_url: str, auth_key: str, sleep_requests: int = 6) -> dict | None:
    """Fetch full yt-dlp JSON metadata for a single track."""
    track_url = clean_url(track_url)
    auth_args = ["--username", "oauth", "--password", auth_key] if auth_key else []
    sleep_args = ["--sleep-requests", str(sleep_requests)] if sleep_requests > 0 else []
    try:
        result = subprocess.run(
            [
                "yt-dlp",
                "--no-warnings",
                "-J",
                *auth_args,
                *sleep_args,
                track_url,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(result.stdout)
    except Exception as e:
        log_error(f"Metadata fetch error for {track_url}: {e}")
        return None


# Artwork

def get_artwork_url(metadata: dict) -> str | None:
    """Return the URL of the highest-resolution thumbnail available."""
    thumbnails = metadata.get("thumbnails") or []
    if thumbnails:
        best = max(thumbnails, key=lambda t: t.get("width") or 0)
        url = best.get("url")
        if url:
            return url
    return metadata.get("thumbnail") or None


def _fetch_artwork(url: str) -> bytes | None:
    """Download raw image bytes from a URL. Returns None on any failure."""
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return resp.read()
    except Exception:
        return None


def embed_artwork(aiff_path: str, image_data: bytes) -> None:
    """Embed a JPEG cover image into an AIFF file's ID3v2 tags via mutagen."""
    audio = AIFF(aiff_path)
    if audio.tags is None:
        audio.add_tags()
    audio.tags.add(
        APIC(
            encoding=3,         # UTF-8
            mime="image/jpeg",
            type=3,             # Cover (front)
            desc="Cover",
            data=image_data,
        )
    )
    audio.save()


# Download pipeline

def download_track(
    track_url: str,
    auth_key: str,
    output_dir: str = ".",
    log_file: str = None,
    progress_callback=None,
    sleep_requests: int = 6,
) -> tuple[bool, str]:
    """
    Download a SoundCloud track as WAV via yt-dlp, convert to AIFF via ffmpeg,
    then embed cover art and metadata tags via mutagen.

    Returns (True, output_path) on success or (False, error_message) on failure.
    progress_callback(message) is called at each pipeline stage when provided.
    Artwork embedding failures are non-fatal and logged but do not fail the download.
    """
    log_file = log_file or LOG_FILE
    track_url = clean_url(track_url)

    def _progress(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    try:
        _progress("Fetching metadata…")
        metadata = get_track_metadata(track_url, auth_key, sleep_requests)
        if not metadata:
            msg = f"Failed to get metadata for: {track_url}"
            log_error(msg, log_file)
            return False, msg

        parsed = parse_title(metadata.get("title", ""))
        title = sanitize(parsed["title"].strip())
        artist = sanitize((parsed["artist"] or metadata.get("uploader", "")).strip())
        genre = metadata.get("genre", "")
        artwork_url = get_artwork_url(metadata)

        wav_path = os.path.join(output_dir, f"temp_{metadata.get('id', 'track')}.wav")
        final_filename = f"{artist} - {title}.aiff".replace("/", "_").replace("\\", "_")
        final_path = os.path.join(output_dir, final_filename)

        _progress("Downloading audio…")
        auth_args = ["--username", "oauth", "--password", auth_key] if auth_key else []
        sleep_args = ["--sleep-requests", str(sleep_requests)] if sleep_requests > 0 else []
        subprocess.run(
            [
                "yt-dlp",
                "--no-warnings",
                "--quiet",
                "-f", "ba",
                "--extract-audio",
                "--audio-format", "wav",
                "--output", wav_path,
                *auth_args,
                *sleep_args,
                track_url,
            ],
            check=True,
            capture_output=True,
        )

        _progress("Converting to AIFF…")
        meta_args = [
            "-metadata", f"title={title}",
            "-metadata", f"artist={artist}",
        ]
        if genre:
            meta_args += ["-metadata", f"genre={genre}"]

        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel", "error",
                "-i", wav_path,
                "-write_id3v2", "1",
            ]
            + meta_args
            + ["-f", "aiff", final_path],
            check=True,
            capture_output=True,
        )

        os.remove(wav_path)

        _progress("Embedding artwork…")
        if artwork_url:
            image_data = _fetch_artwork(artwork_url)
            if image_data:
                try:
                    embed_artwork(final_path, image_data)
                except Exception as e:
                    log_error(f"Artwork embedding failed for {track_url}: {e}", log_file)

        return True, final_path

    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode() if e.stderr else str(e)
        log_error(f"Subprocess error for {track_url}:\n{stderr}", log_file)
        return False, f"Subprocess error: {stderr[:300]}"
    except Exception as e:
        log_error(f"Unexpected error for {track_url}: {e}", log_file)
        return False, str(e)


# CLI

def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python -m app.downloader <track_or_playlist_url>")
        sys.exit(1)

    auth_key = load_auth_key()
    if not auth_key:
        print(f"Error: '{AUTH_KEY_FILE}' not found or empty.")
        print("Create this file containing only your SoundCloud OAuth token.")
        sys.exit(1)

    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
    except Exception:
        print("Error: ffmpeg is not installed or not in PATH.")
        sys.exit(1)

    url = clean_url(sys.argv[1])
    base_dir = DEFAULT_DOWNLOADS_DIR

    if is_playlist_url(url):
        tracks, playlist_name = get_playlist_tracks(url)
        if not tracks:
            print("No tracks found in playlist.")
            return

        # Playlists go into downloads/<playlist_name>/
        folder = os.path.join(base_dir, sanitize(playlist_name))
        os.makedirs(folder, exist_ok=True)
        print(f"Found {len(tracks)} tracks in '{playlist_name}' → {folder}/")

        for track_url in tracks:
            success, result = download_track(track_url, auth_key, folder)
            icon = "✓" if success else "✗"
            name = os.path.basename(result) if success else result
            print(f"  {icon} {name}")
            if success:
                time.sleep(5)
    else:
        # Single tracks go directly into downloads/
        os.makedirs(base_dir, exist_ok=True)
        success, result = download_track(url, auth_key, base_dir)
        print(f"{'✓' if success else '✗'} {result}")


if __name__ == "__main__":
    main()
