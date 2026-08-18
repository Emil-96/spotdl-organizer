import logging
from typing import Any, Dict, Iterator

import spotipy
from spotipy.cache_handler import CacheFileHandler
from spotipy.oauth2 import SpotifyOAuth

from .config import Settings

log = logging.getLogger(__name__)


def build_oauth(settings: Settings, open_browser: bool = False) -> SpotifyOAuth:
    settings.spotipy_cache.parent.mkdir(parents=True, exist_ok=True)
    return SpotifyOAuth(
        client_id=settings.client_id,
        client_secret=settings.client_secret,
        redirect_uri=settings.redirect_uri,
        scope=settings.scope,
        cache_handler=CacheFileHandler(cache_path=str(settings.spotipy_cache)),
        open_browser=open_browser,
    )


class SpotifyClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._sp = spotipy.Spotify(
            auth_manager=build_oauth(settings),
            requests_timeout=30,
            retries=5,
            status_retries=5,
            backoff_factor=0.5,
        )
        self._album_groups = settings.artist_album_groups

    def iter_saved_tracks(self) -> Iterator[Dict[str, Any]]:
        offset = 0
        while True:
            page = self._sp.current_user_saved_tracks(limit=50, offset=offset)
            items = page.get("items", [])
            for item in items:
                yield item
            if page.get("next") and items:
                offset += len(items)
            else:
                break

    def iter_followed_artists(self) -> Iterator[Dict[str, Any]]:
        after = None
        while True:
            page = self._sp.current_user_followed_artists(limit=50, after=after)["artists"]
            for artist in page.get("items", []):
                yield artist
            cursors = page.get("cursors") or {}
            after = cursors.get("after")
            if not after or not page.get("next"):
                break

    def iter_artist_albums(self, artist_id: str) -> Iterator[Dict[str, Any]]:
        offset = 0
        while True:
            page = self._sp.artist_albums(
                artist_id, include_groups=self._album_groups, limit=50, offset=offset
            )
            items = page.get("items", [])
            for album in items:
                yield album
            if page.get("next") and items:
                offset += len(items)
            else:
                break

    def iter_album_tracks(self, album_id: str) -> Iterator[Dict[str, Any]]:
        offset = 0
        while True:
            page = self._sp.album_tracks(album_id, limit=50, offset=offset)
            items = page.get("items", [])
            for track in items:
                yield track
            if page.get("next") and items:
                offset += len(items)
            else:
                break
