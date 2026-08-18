import logging
from pathlib import Path
from typing import Optional

from mutagen import File as MutagenFile
from mutagen.id3 import ID3, TXXX

try:
    from mutagen.mp4 import MP4
except Exception:  # pragma: no cover - MP4 support is optional
    MP4 = None  # type: ignore

log = logging.getLogger(__name__)

SPOTIFY_ID_DESC = "SPOTIFY_ID"
_MP4_SPOTIFY_ID = "----:spotdl:SPOTIFY_ID"
_MP4_WOAS = "----:spotdl:WOAS"


def _id_from_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    value = url.split("?")[0].rstrip("/")
    if "open.spotify.com/track/" in value:
        return value.rsplit("/", 1)[-1] or None
    if value.startswith("spotify:track:"):
        return value.rsplit(":", 1)[-1] or None
    return None


def extract_spotify_id(path: Path) -> Optional[str]:
    """Recover the Spotify track ID embedded by spotdl (WOAS) or by us (SPOTIFY_ID)."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".mp3":
            return _extract_mp3(path)
        if suffix in (".m4a", ".mp4") and MP4 is not None:
            return _extract_mp4(path)
        return _extract_vorbis(path)
    except Exception:
        log.debug("Failed to read tags from %s", path, exc_info=True)
        return None


def _extract_mp3(path: Path) -> Optional[str]:
    id3 = ID3(path)
    for frame in id3.getall("TXXX"):
        if frame.desc == SPOTIFY_ID_DESC and frame.text:
            return str(frame.text[0])
    woas = id3.getall("WOAS")
    if woas:
        return _id_from_url(getattr(woas[0], "url", None))
    return None


def _extract_mp4(path: Path) -> Optional[str]:
    mp4 = MP4(path)
    for key in (_MP4_SPOTIFY_ID, _MP4_WOAS):
        if key in mp4:
            value = bytes(mp4[key][0]).decode("utf-8", "ignore")
            return value if key.endswith("SPOTIFY_ID") else _id_from_url(value)
    return None


def _extract_vorbis(path: Path) -> Optional[str]:
    audio = MutagenFile(path)
    if audio is None:
        return None
    for key in ("spotify_id", "woas"):
        if key in audio:
            raw = audio[key][0]
            sid = raw if key == "spotify_id" else _id_from_url(raw)
            if sid:
                return sid
    return None


def ensure_spotify_id(path: Path, spotify_id: str) -> None:
    """Write an explicit SPOTIFY_ID tag (belt-and-suspenders for beets/Picard)."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".mp3":
            id3 = ID3(path)
            if not any(f.desc == SPOTIFY_ID_DESC for f in id3.getall("TXXX")):
                id3.add(TXXX(encoding=3, desc=SPOTIFY_ID_DESC, text=[spotify_id]))
                id3.save(path)
        elif suffix in (".m4a", ".mp4") and MP4 is not None:
            mp4 = MP4(path)
            if _MP4_SPOTIFY_ID not in mp4:
                mp4[_MP4_SPOTIFY_ID] = [spotify_id.encode("utf-8")]
                mp4.save()
        else:
            audio = MutagenFile(path)
            if audio is not None and "spotify_id" not in audio:
                audio["spotify_id"] = [spotify_id]
                audio.save()
    except Exception:
        log.debug("Failed to write SPOTIFY_ID tag on %s", path, exc_info=True)
