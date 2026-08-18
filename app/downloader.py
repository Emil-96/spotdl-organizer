import logging
import subprocess
import sys
from pathlib import Path
from typing import Dict

from . import tags
from .config import Settings
from .db import Database

log = logging.getLogger(__name__)

AUDIO_SUFFIXES = {".mp3", ".m4a", ".mp4", ".flac", ".opus", ".ogg", ".wav"}


class DownloadJob:
    def __init__(self, settings: Settings, db: Database):
        self.settings = settings
        self.db = db

    def run(self) -> int:
        pending = self.db.get_pending_tracks(
            self.settings.download_batch_size, self.settings.max_retries
        )
        urls = [row["spotify_url"] for row in pending if row["spotify_url"]]
        if not urls:
            return 0

        log.info("Downloading batch of %d tracks", len(urls))
        self._invoke_spotdl(urls)

        found = self._scan_staging()
        completed = 0
        for row in pending:
            spotify_id = row["spotify_id"]
            path = found.get(spotify_id)
            if path:
                tags.ensure_spotify_id(path, spotify_id)
                self.db.mark_downloaded(spotify_id, str(path))
                completed += 1
            else:
                self.db.mark_failed(
                    spotify_id,
                    "file not found in staging after download",
                    self.settings.max_retries,
                )
        log.info("Download cycle: %d/%d succeeded", completed, len(pending))
        return completed

    def _invoke_spotdl(self, urls) -> None:
        self.settings.staging_dir.mkdir(parents=True, exist_ok=True)
        output = str(self.settings.staging_dir / self.settings.output_template)
        cmd = [
            sys.executable, "-m", "spotdl", "download", *urls,
            "--output", output,
            "--format", self.settings.audio_format,
            "--threads", str(self.settings.spotdl_threads),
        ]
        if self.settings.bitrate:
            cmd += ["--bitrate", self.settings.bitrate]

        try:
            result = subprocess.run(
                cmd, cwd=str(self.settings.staging_dir), capture_output=True, text=True
            )
        except Exception:
            log.exception("spotdl invocation raised")
            return

        if result.returncode != 0:
            log.warning("spotdl exited %d: %s", result.returncode, (result.stderr or "")[-2000:])
        else:
            log.debug("spotdl output: %s", (result.stdout or "")[-2000:])

    def _scan_staging(self) -> Dict[str, Path]:
        mapping: Dict[str, Path] = {}
        if not self.settings.staging_dir.exists():
            return mapping
        for path in self.settings.staging_dir.rglob("*"):
            if path.suffix.lower() in AUDIO_SUFFIXES and path.is_file():
                spotify_id = tags.extract_spotify_id(path)
                if spotify_id:
                    mapping[spotify_id] = path
        return mapping
