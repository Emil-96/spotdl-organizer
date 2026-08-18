import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    spotify_id      TEXT PRIMARY KEY,
    title           TEXT,
    artists         TEXT,
    album           TEXT,
    spotify_url     TEXT,
    isrc            TEXT,
    source          TEXT,
    added_at        TEXT,
    first_seen_at   TEXT,
    download_status TEXT NOT NULL DEFAULT 'pending',
    downloaded      INTEGER NOT NULL DEFAULT 0,
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT,
    file_path       TEXT,
    updated_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_tracks_pending ON tracks (downloaded, attempts);

CREATE TABLE IF NOT EXISTS artists (
    spotify_id            TEXT PRIMARY KEY,
    name                  TEXT,
    followed              INTEGER NOT NULL DEFAULT 1,
    last_synced_at        TEXT,
    discography_synced_at TEXT
);

CREATE TABLE IF NOT EXISTS sync_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    type        TEXT NOT NULL,
    started_at  TEXT,
    finished_at TEXT,
    items_added INTEGER,
    error       TEXT
);
"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=30000")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def upsert_track(
        self,
        *,
        spotify_id: str,
        title: Optional[str],
        artists: Optional[str],
        album: Optional[str],
        spotify_url: Optional[str],
        isrc: Optional[str],
        source: str,
        added_at: Optional[str],
    ) -> bool:
        """Insert or update a track. Returns True if the row was newly inserted."""
        now = _utcnow()
        with self._connect() as conn:
            existed = conn.execute(
                "SELECT 1 FROM tracks WHERE spotify_id=?", (spotify_id,)
            ).fetchone()
            conn.execute(
                """
                INSERT INTO tracks (spotify_id, title, artists, album, spotify_url, isrc,
                                    source, added_at, first_seen_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(spotify_id) DO UPDATE SET
                    title=excluded.title,
                    artists=excluded.artists,
                    album=excluded.album,
                    spotify_url=excluded.spotify_url,
                    isrc=COALESCE(excluded.isrc, tracks.isrc),
                    source=CASE WHEN excluded.source='liked' THEN 'liked' ELSE tracks.source END,
                    added_at=COALESCE(tracks.added_at, excluded.added_at),
                    updated_at=excluded.updated_at
                """,
                (spotify_id, title, artists, album, spotify_url, isrc, source, added_at, now, now),
            )
            return existed is None

    def upsert_artist(self, spotify_id: str, name: Optional[str]) -> None:
        now = _utcnow()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO artists (spotify_id, name, followed, last_synced_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(spotify_id) DO UPDATE SET
                    name=excluded.name,
                    followed=1,
                    last_synced_at=excluded.last_synced_at
                """,
                (spotify_id, name, now),
            )

    def mark_artist_discography_synced(self, spotify_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE artists SET discography_synced_at=? WHERE spotify_id=?",
                (_utcnow(), spotify_id),
            )

    def get_pending_tracks(self, limit: int, max_retries: int) -> List[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                """
                SELECT spotify_id, spotify_url, title FROM tracks
                WHERE downloaded=0 AND attempts < ?
                ORDER BY first_seen_at
                LIMIT ?
                """,
                (max_retries, limit),
            ).fetchall()

    def mark_downloaded(self, spotify_id: str, file_path: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tracks SET downloaded=1, download_status='done', file_path=?,
                    last_error=NULL, updated_at=? WHERE spotify_id=?
                """,
                (file_path, _utcnow(), spotify_id),
            )

    def mark_failed(self, spotify_id: str, error: str, max_retries: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tracks SET
                    attempts=attempts+1,
                    download_status=CASE WHEN attempts+1 >= ? THEN 'failed' ELSE 'pending' END,
                    last_error=?, updated_at=?
                WHERE spotify_id=?
                """,
                (max_retries, error, _utcnow(), spotify_id),
            )

    def reconcile_file(self, spotify_id: str, file_path: str) -> int:
        """Point a known track row at its organized file. Returns rows changed."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE tracks SET file_path=?, downloaded=1, download_status='done', updated_at=?
                WHERE spotify_id=? AND (file_path IS NULL OR file_path != ?)
                """,
                (file_path, _utcnow(), spotify_id, file_path),
            )
            return cur.rowcount

    def record_sync_run(
        self, run_type: str, started_at: str, finished_at: str, items_added: int, error: Optional[str]
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sync_runs (type, started_at, finished_at, items_added, error) VALUES (?, ?, ?, ?, ?)",
                (run_type, started_at, finished_at, items_added, error),
            )

    def stats(self) -> Dict[str, Any]:
        with self._connect() as conn:
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(downloaded), 0) AS downloaded,
                    COALESCE(SUM(CASE WHEN download_status='failed' THEN 1 ELSE 0 END), 0) AS failed,
                    COALESCE(SUM(CASE WHEN downloaded=0 AND download_status!='failed' THEN 1 ELSE 0 END), 0) AS pending
                FROM tracks
                """
            ).fetchone()
            runs = conn.execute(
                "SELECT type, MAX(finished_at) AS finished FROM sync_runs WHERE error IS NULL GROUP BY type"
            ).fetchall()
            artist_count = conn.execute(
                "SELECT COUNT(*) AS c FROM artists WHERE followed=1"
            ).fetchone()
        return {
            "tracks_total": totals["total"],
            "tracks_downloaded": totals["downloaded"],
            "tracks_pending": totals["pending"],
            "tracks_failed": totals["failed"],
            "followed_artists": artist_count["c"],
            "last_successful_run": {row["type"]: row["finished"] for row in runs},
        }
