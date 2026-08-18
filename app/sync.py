import logging
from typing import Any, Dict, Optional

from .config import Settings
from .db import Database
from .spotify_client import SpotifyClient

log = logging.getLogger(__name__)


def _join_artists(artists: list) -> str:
    return ", ".join(a.get("name", "") for a in artists if a.get("name"))


def _track_url(track: Dict[str, Any]) -> Optional[str]:
    url = (track.get("external_urls") or {}).get("spotify")
    if url:
        return url
    track_id = track.get("id")
    return f"https://open.spotify.com/track/{track_id}" if track_id else None


class SyncJob:
    def __init__(self, settings: Settings, db: Database, spotify: SpotifyClient):
        self.settings = settings
        self.db = db
        self.spotify = spotify

    def run(self) -> int:
        added = self._sync_liked()
        added += self._sync_followed_artists()
        log.info("Sync complete: %d new tracks", added)
        return added

    def _sync_liked(self) -> int:
        added = 0
        for item in self.spotify.iter_saved_tracks():
            track = item.get("track")
            if not track or not track.get("id"):
                continue
            isrc = (track.get("external_ids") or {}).get("isrc")
            if self.db.upsert_track(
                spotify_id=track["id"],
                title=track.get("name"),
                artists=_join_artists(track.get("artists", [])),
                album=(track.get("album") or {}).get("name"),
                spotify_url=_track_url(track),
                isrc=isrc,
                source="liked",
                added_at=item.get("added_at"),
            ):
                added += 1
        log.info("Liked songs: %d new tracks", added)
        return added

    def _sync_followed_artists(self) -> int:
        artists = list(self.spotify.iter_followed_artists())
        for artist in artists:
            self.db.upsert_artist(artist["id"], artist.get("name"))
        log.info("Following %d artists; fetching catalogs", len(artists))
        added = 0
        for artist in artists:
            added += self._sync_artist_catalog(artist)
        return added

    def _sync_artist_catalog(self, artist: Dict[str, Any]) -> int:
        added = 0
        seen_albums = set()
        for album in self.spotify.iter_artist_albums(artist["id"]):
            album_id = album.get("id")
            if not album_id or album_id in seen_albums:
                continue
            seen_albums.add(album_id)
            for track in self.spotify.iter_album_tracks(album_id):
                if not track.get("id"):
                    continue
                if self.db.upsert_track(
                    spotify_id=track["id"],
                    title=track.get("name"),
                    artists=_join_artists(track.get("artists", [])),
                    album=album.get("name"),
                    spotify_url=_track_url(track),
                    isrc=None,
                    source="artist",
                    added_at=None,
                ):
                    added += 1
        self.db.mark_artist_discography_synced(artist["id"])
        if added:
            log.info("Artist '%s': %d new tracks", artist.get("name"), added)
        return added
