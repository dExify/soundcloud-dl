# SoundCloud Downloader

A desktop GUI application for downloading SoundCloud tracks and playlists as high-quality AIFF files with embedded metadata and cover art.

---

## Features

- **Track & playlist downloads** — paste any SoundCloud track or playlist URL and it is auto-detected
- **AIFF output** — audio is downloaded in the best available quality and converted to AIFF via ffmpeg
- **Embedded metadata** — title, artist, and genre tags are written into every file
- **Embedded cover art** — the highest-resolution artwork available is fetched and embedded as an ID3v2 APIC frame via mutagen
- **Download queue** — multiple URLs can be queued; each shows live status (queued / downloading / converting / done / failed)
- **Retry failed downloads** — individual retry button per failed item, plus a one-click "Retry All Failed" action
- **Persistent failure list** — failed downloads are saved to `failed_downloads.json` on exit and restored automatically on next launch, ready to retry
- **Playlist folders** — playlist tracks are saved into a named subfolder (`downloads/<playlist name>/`); single tracks go directly into `downloads/`
- **Configurable settings** — download delay, output directory, and OAuth token are all adjustable in-app
- **Error log viewer** — the Log tab shows a live view of `error.log` with refresh and clear actions
- **CLI mode** — can also be used headlessly via `python -m app.downloader <url>`

---

## Requirements

| Dependency | Purpose |
|---|---|
| Python 3.10+ | Runtime |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Audio download and metadata extraction |
| [ffmpeg](https://ffmpeg.org/) | WAV → AIFF conversion |
| [customtkinter](https://github.com/TomSchimansky/CustomTkinter) | GUI framework |
| [mutagen](https://mutagen.readthedocs.io/) | Cover art embedding in AIFF files |

Install Python dependencies:

```bash
pip install -r requirements.txt
```

Install system dependencies:

- Homebrew
```bash
brew install ffmpeg yt-dlp
```

- Winget
```bash
winget install Gyan.FFmpeg yt-dlp.yt-dlp
```
---

## Setup

### 1. Get your SoundCloud OAuth token

1. Open SoundCloud in a browser and log in
2. Open DevTools → Network tab
3. Play any track and look for requests to `api-v2.soundcloud.com`
4. Find the `Authorization` request header — it looks like `OAuth X-XXXXXX-XXXXXXXX-XXXXXXXXXXXXXXXX`
5. Copy everything **after** `OAuth ` (the token itself)

### 2. Save the token

Either paste it into the **Settings → OAuth Token** field in the app and click **Save Token**, or create `auth_key.secret` manually in the project folder:

```
X-XXXXXX-XXXXXXXX-XXXXXXXXXXXXXXXX
```

> `auth_key.secret` is listed in `.gitignore` and will never be committed.

---

## Usage

### GUI

```bash
python main.py
```

1. Paste a track or playlist URL into the URL bar and press **Enter** or click **Add to Queue**
2. The **Paste & Add** button reads directly from the clipboard
3. Downloads run sequentially in the background; the queue shows live status
4. Failed downloads show an inline **Retry** button; use **Retry All Failed** in the toolbar to retry everything at once
5. Completed downloads can be removed from the list with **Clear Completed**
6. The **Save Failed List** button forces an immediate write of `failed_downloads.json`

### Settings tab

| Setting | Default | Description |
|---|---|---|
| OAuth Token | *(from auth_key.secret)* | Your SoundCloud login token |
| Output Directory | `downloads/` in app folder | Where files are saved; use **Browse…** or **Reset** to restore the default |
| Download Delay | 5 seconds | Wait time between consecutive downloads to reduce rate-limiting |

### CLI (headless)

```bash
python -m app.downloader <url>
```

Single track and playlist URLs are both supported. Output goes to `downloads/` in the project folder using the same folder structure as the GUI.

---

## Output structure

```
downloads/
├── Artist - Track Title.aiff          ← single track
└── Playlist Name/
    ├── Artist - Track One.aiff        ← playlist track
    └── Artist - Track Two.aiff
```

---

## Limitations

- **OAuth token required** — SoundCloud requires authentication to stream audio. Tokens expire and will need to be refreshed periodically (typically every few weeks to months).
- **Sequential downloads only** — tracks download one at a time to avoid triggering SoundCloud rate limits.
- **SoundCloud Go+ tracks** — tracks that require a paid subscription can only be downloaded if your account has an active subscription and your token reflects that.
- **Rate limiting** — downloading large playlists quickly may result in temporary blocks from SoundCloud. The download delay setting (default 5 s) tries to mitigate this.
- **AIFF cover art compatibility** — artwork is embedded via ID3v2 APIC tags. Most DJ software (rekordbox, Serato, Traktor) and Apple applications read these correctly; some older players may not display the art.
- **Filename sanitisation** — characters outside `a–z A–Z 0–9 - _ .` are stripped from filenames. Titles with heavy use of special characters may appear truncated.
- **No concurrent downloads** — the worker processes one track at a time; there is no parallel download mode.

---

## Project structure

```
soundcloud-dl/
├── main.py                   # Entry point — launches the GUI
├── requirements.txt
├── auth_key.secret              # Your token (gitignored, create manually)
├── auth_key.example.txt      # Template
├── .gitignore
└── app/
    ├── config.py             # Constants, file paths, config/auth/failure I/O
    ├── models.py             # DownloadItem data class
    ├── downloader.py         # yt-dlp + ffmpeg + mutagen pipeline; CLI entry point
    └── gui/
        ├── app.py            # Main application window
        └── widgets.py        # DownloadRow queue item widget
```

---

## Troubleshooting

**"Auth Token Missing" warning on launch**
→ Create `auth_key.secret` with your token, or paste it in Settings → OAuth Token and click Save Token.

**Downloads fail with a subprocess error**
→ Check the Log tab for details. Common causes: expired token, track is private or geo-restricted, or yt-dlp needs updating (`pip install -U yt-dlp`).

**ffmpeg not found**
→ Install ffmpeg and make sure it is on your `PATH`: `brew install ffmpeg` on macOS.

**Cover art not showing in DJ software**
→ Re-analyse / re-import the track in your DJ software. Most applications cache metadata and need a manual refresh after files are modified.

**UI feels slow**
→ A large number of items in the queue increases rendering overhead. Use **Clear Completed** regularly to keep the list short.
