"""APScheduler background jobs for automated scanning and cleanup."""
import logging
import pytz
from datetime import datetime, timezone, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from app.config import settings

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler(
    timezone=pytz.timezone(settings.SCHEDULER_TIMEZONE)
)


def start_scheduler():
    """Register and start all background jobs."""
    tz = settings.SCHEDULER_TIMEZONE
    interval = settings.SCAN_INTERVAL_HOURS

    scheduler.add_job(
        run_arbitrage_scan,
        trigger="interval",
        hours=interval,
        id="arbitrage_scan",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    logger.info("Scheduled arbitrage scan every %d hours", interval)

    scheduler.add_job(
        cleanup_old_deals,
        trigger="cron",
        hour=3,
        minute=0,
        timezone=tz,
        id="cleanup_old_deals",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    logger.info("Scheduled deal cleanup daily at 3am %s", tz)

    scheduler.start()
    logger.info("Scheduler started")


def shutdown_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")


def run_arbitrage_scan(retailer: str = "all"):
    """Triggered by scheduler — runs a full scan of all retailers."""
    from app.database import SessionLocal
    from app.services.arbitrage_service import run_scan

    db = SessionLocal()
    try:
        logger.info("Scheduled scan starting (retailer=%s)", retailer)
        scan_run = run_scan(db, retailer=retailer)
        logger.info(
            "Scheduled scan complete: %d items scanned, %d deals found",
            scan_run.items_scanned,
            scan_run.deals_found,
        )
    except Exception as e:
        logger.error("Scheduled scan failed: %s", e)
    finally:
        db.close()


def cleanup_old_deals():
    """Archive 'new' status deals older than 14 days."""
    from app.database import SessionLocal
    from app.models.deal import ArbitrageDeal
    from sqlalchemy import and_

    db = SessionLocal()
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
        old_deals = (
            db.query(ArbitrageDeal)
            .filter(
                and_(
                    ArbitrageDeal.status == "new",
                    ArbitrageDeal.created_at < cutoff,
                )
            )
            .all()
        )

        count = len(old_deals)
        for deal in old_deals:
            deal.status = "archived"
        db.commit()

        if count:
            logger.info("Cleanup: archived %d old deals", count)
    except Exception as e:
        logger.error("Deal cleanup failed: %s", e)
    finally:
        db.close()


def get_scheduler_status() -> dict:
    jobs = []
    for job in scheduler.get_jobs():
        next_run = job.next_run_time
        jobs.append({
            "id": job.id,
            "next_run": next_run.isoformat() if next_run else None,
        })
    return {
        "running": scheduler.running,
        "jobs": jobs,
    }
