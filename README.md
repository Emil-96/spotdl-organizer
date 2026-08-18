# library-organizer

Self-hosted service that keeps your Spotify **liked songs** and the **full catalogs of the
artists you follow** mirrored to your home server via [spotdl](https://github.com/spotDL/spotify-downloader).

It periodically:

1. Queries the Spotify Web API for your liked tracks and followed-artist discographies.
2. Records every track in a local SQLite DB keyed by **Spotify ID**, with a per-track download state.
3. Feeds not-yet-downloaded tracks to spotdl (downloaded into a `staging/` inbox).
4. Reconciles the DB against your organized `library/` so each Spotify ID stays linked to its file
   even after **beets**/**Picard** move and rename it.

Runs as a single Docker Compose service, monitored via `docker logs` and a container healthcheck.

## How Spotify IDs survive beets/Picard

spotdl embeds the Spotify track URL in a durable tag on every download
(`WOAS` for MP3, `----:spotdl:WOAS` for M4A, `woas` comment for FLAC/OGG/OPUS), plus the `ISRC`
(`TSRC`). This service additionally writes an explicit `SPOTIFY_ID` tag (`TXXX:SPOTIFY_ID` /
freeform / Vorbis comment). The reconcile job reads these tags back to relocate files in the DB.

> beets and Picard preserve existing tags by default. In **Picard**, keep *"Clear existing tags"*
> **off**, or add `WOAS` and `SPOTIFY_ID` to the preserved-tags list, so the identifiers are not stripped.

## Directory layout on the host

| Host dir    | Container | Purpose                                            |
| ----------- | --------- | -------------------------------------------------- |
| `./staging` | `/staging`| spotdl download inbox (beets/Picard import from here) |
| `./library` | `/library`| your organized library (mounted read-only)         |
| `./data`    | `/data`   | SQLite DB + Spotify OAuth token cache              |

## Setup

### 1. Create a Spotify app

1. Go to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) and create an app.
2. Add a Redirect URI (e.g. `http://127.0.0.1:8888/callback`).
3. Copy the Client ID and Client Secret.

### 2. Configure

```bash
cp .env.example .env
# edit .env: set SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SPOTIFY_REDIRECT_URI (matching the app)
mkdir -p staging library data
```

### 3. Build

```bash
docker compose build
```

### 4. One-time Spotify authorization

Liked songs and followed artists require user OAuth. Run the interactive bootstrap once; it prints
a URL, you authorize in a browser, then paste the redirect URL back:

```bash
docker compose run --rm library-organizer python -m app.authorize
```

This writes a token cache to `./data/.spotipy-cache`, which is refreshed automatically afterward.

### 5. Run

```bash
docker compose up -d
```

## Monitoring

```bash
docker compose logs -f            # structured logs
docker ps                         # HEALTH column (healthy/unhealthy)
curl http://localhost:8080/health # JSON stats (totals, pending, failed, last run times)
```

## Configuration

All options live in `.env` (see `.env.example`). Notable ones:

- `SYNC_INTERVAL_MINUTES` / `DOWNLOAD_INTERVAL_MINUTES` / `RECONCILE_INTERVAL_MINUTES` — schedules.
- `ARTIST_ALBUM_GROUPS` — defaults to the full catalog (`album,single,compilation,appears_on`).
  Narrow it (e.g. `album,single`) to download less per artist.
- `DOWNLOAD_BATCH_SIZE`, `MAX_RETRIES`, `AUDIO_FORMAT`, `BITRATE`, `SPOTDL_THREADS`, `OUTPUT_TEMPLATE`.
- `PUID` / `PGID` — ownership of files written to `./staging` and `./data`.

## How downloads are tracked

- The sync job marks new tracks `pending`.
- The download job runs spotdl on a batch of pending track URLs, then scans `staging/`, reads the
  embedded Spotify ID from each new file, and flips the matching DB rows to `done` (recording the path).
  Tracks with no resulting file have their `attempts` incremented and are retried until `MAX_RETRIES`.
- The reconcile job scans `library/` and updates `file_path` for any Spotify ID it finds, so moves by
  beets/Picard don't lose the link.

## Notes

- spotdl sources audio from YouTube; default quality is 128 kbps.
- Downloading copyrighted material may be subject to local law; you are responsible for your use.
