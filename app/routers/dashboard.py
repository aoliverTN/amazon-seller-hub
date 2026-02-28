from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.models.deal import ArbitrageDeal
from app.models.scan_run import ScanRun
from app.models.listing import Listing
from app.services.scheduler_service import get_scheduler_status
from app.config import settings

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    total_deals = db.query(func.count(ArbitrageDeal.id)).scalar()
    new_deals = db.query(func.count(ArbitrageDeal.id)).filter(ArbitrageDeal.status == "new").scalar()
    saved_deals = db.query(func.count(ArbitrageDeal.id)).filter(ArbitrageDeal.status == "saved").scalar()
    starred_deals = db.query(func.count(ArbitrageDeal.id)).filter(ArbitrageDeal.is_starred == True).scalar()
    total_listings = db.query(func.count(Listing.id)).scalar()
    draft_listings = db.query(func.count(Listing.id)).filter(Listing.status == "draft").scalar()
    submitted_listings = db.query(func.count(Listing.id)).filter(Listing.status == "submitted").scalar()

    last_scan = db.query(ScanRun).order_by(ScanRun.id.desc()).first()

    top_deals = (
        db.query(ArbitrageDeal)
        .filter(
            ArbitrageDeal.margin_pct != None,
            ArbitrageDeal.status.in_(["new", "saved"]),
        )
        .order_by(ArbitrageDeal.margin_pct.desc())
        .limit(5)
        .all()
    )

    return {
        "deals": {
            "total": total_deals,
            "new": new_deals,
            "saved": saved_deals,
            "starred": starred_deals,
        },
        "listings": {
            "total": total_listings,
            "draft": draft_listings,
            "submitted": submitted_listings,
        },
        "last_scan": last_scan.to_dict() if last_scan else None,
        "top_deals": [d.to_dict() for d in top_deals],
        "scheduler": get_scheduler_status(),
        "config": {
            "pa_api_configured": settings.pa_api_configured(),
            "sp_api_configured": settings.sp_api_configured(),
            "min_margin_threshold": settings.MIN_MARGIN_THRESHOLD,
        },
    }


@router.get("/recent")
def get_recent_deals(limit: int = 10, db: Session = Depends(get_db)):
    deals = (
        db.query(ArbitrageDeal)
        .order_by(ArbitrageDeal.id.desc())
        .limit(limit)
        .all()
    )
    return [d.to_dict() for d in deals]
