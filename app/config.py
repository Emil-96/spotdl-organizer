import os
from dataclasses import dataclass
from pathlib import Path


def _get_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return int(value)


@dataclass(frozen=True)
class Settings:
    client_id: str
    client_secret: str
    redirect_uri: str
    scope: str

    data_dir: Path
    staging_dir: Path
    library_dir: Path
    db_path: Path
    spotipy_cache: Path

    sync_interval_minutes: int
    download_interval_minutes: int
    reconcile_interval_minutes: int

    download_batch_size: int
    max_retries: int

    audio_format: str
    bitrate: str
    spotdl_threads: int
    output_template: str
    artist_album_groups: str

    health_port: int
    health_max_staleness_minutes: int
    log_level: str


def load_settings() -> Settings:
    data_dir = Path(os.environ.get("DATA_DIR", "/data"))
    return Settings(
        client_id=os.environ.get("SPOTIFY_CLIENT_ID", ""),
        client_secret=os.environ.get("SPOTIFY_CLIENT_SECRET", ""),
        redirect_uri=os.environ.get("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback"),
        scope="user-library-read user-follow-read",
        data_dir=data_dir,
        staging_dir=Path(os.environ.get("STAGING_DIR", "/staging")),
        library_dir=Path(os.environ.get("LIBRARY_DIR", "/library")),
        db_path=data_dir / "library.db",
        spotipy_cache=data_dir / ".spotipy-cache",
        sync_interval_minutes=_get_int("SYNC_INTERVAL_MINUTES", 360),
        download_interval_minutes=_get_int("DOWNLOAD_INTERVAL_MINUTES", 15),
        reconcile_interval_minutes=_get_int("RECONCILE_INTERVAL_MINUTES", 60),
        download_batch_size=_get_int("DOWNLOAD_BATCH_SIZE", 20),
        max_retries=_get_int("MAX_RETRIES", 3),
        audio_format=os.environ.get("AUDIO_FORMAT", "mp3"),
        bitrate=os.environ.get("BITRATE", ""),
        spotdl_threads=_get_int("SPOTDL_THREADS", 4),
        output_template=os.environ.get(
            "OUTPUT_TEMPLATE", "{artists} - {title} [{track-id}].{output-ext}"
        ),
        artist_album_groups=os.environ.get(
            "ARTIST_ALBUM_GROUPS", "album,single,compilation,appears_on"
        ),
        health_port=_get_int("HEALTH_PORT", 8080),
        health_max_staleness_minutes=_get_int("HEALTH_MAX_STALENESS_MINUTES", 1440),
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
    )
