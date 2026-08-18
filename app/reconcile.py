import logging

from . import tags
from .config import Settings
from .db import Database
from .downloader import AUDIO_SUFFIXES

log = logging.getLogger(__name__)


class ReconcileJob:
    """Keep the Spotify-ID -> file_path mapping current after beets/Picard move files."""

    def __init__(self, settings: Settings, db: Database):
        self.settings = settings
        self.db = db

    def run(self) -> int:
        library = self.settings.library_dir
        if not library.exists():
            log.info("Library dir %s not present yet; skipping reconcile", library)
            return 0

        updated = 0
        for path in library.rglob("*"):
            if path.suffix.lower() not in AUDIO_SUFFIXES or not path.is_file():
                continue
            spotify_id = tags.extract_spotify_id(path)
            if not spotify_id:
                continue
            if self.db.reconcile_file(spotify_id, str(path)):
                updated += 1
        log.info("Reconcile: refreshed %d file paths from library", updated)
        return updated
