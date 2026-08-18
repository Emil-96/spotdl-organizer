import logging
import time
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from .config import load_settings
from .db import Database
from .downloader import DownloadJob
from .health import start_health_server
from .reconcile import ReconcileJob
from .spotify_client import SpotifyClient
from .sync import SyncJob

log = logging.getLogger(__name__)


def _run_job(db: Database, name: str, func) -> None:
    started = datetime.now(timezone.utc).isoformat()
    error = None
    items = 0
    try:
        items = func() or 0
    except Exception as exc:
        error = str(exc)
        log.exception("Job '%s' failed", name)
    finished = datetime.now(timezone.utc).isoformat()
    db.record_sync_run(name, started, finished, items, error)


def main() -> None:
    settings = load_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    db = Database(settings.db_path)
    db.init_schema()

    spotify = SpotifyClient(settings)
    sync_job = SyncJob(settings, db, spotify)
    download_job = DownloadJob(settings, db)
    reconcile_job = ReconcileJob(settings, db)

    started_at = datetime.now(timezone.utc).isoformat()
    start_health_server(settings, db, started_at)

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        lambda: _run_job(db, "sync", sync_job.run),
        "interval",
        minutes=settings.sync_interval_minutes,
        id="sync",
        next_run_time=datetime.now(timezone.utc),
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        lambda: _run_job(db, "download", download_job.run),
        "interval",
        minutes=settings.download_interval_minutes,
        id="download",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        lambda: _run_job(db, "reconcile", reconcile_job.run),
        "interval",
        minutes=settings.reconcile_interval_minutes,
        id="reconcile",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    log.info(
        "Scheduler started (sync=%dm, download=%dm, reconcile=%dm)",
        settings.sync_interval_minutes,
        settings.download_interval_minutes,
        settings.reconcile_interval_minutes,
    )

    try:
        while True:
            time.sleep(3600)
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()


if __name__ == "__main__":
    main()
