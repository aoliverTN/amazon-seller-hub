import logging
from typing import Optional
from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.database import get_db
from app.models.deal import ArbitrageDeal
from app.models.scan_run import ScanRun

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/arbitrage", tags=["arbitrage"])


class StatusUpdate(BaseModel):
    status: str

class NotesUpdate(BaseModel):
    notes: str


@router.get("/scan")
def trigger_scan(
    background_tasks: BackgroundTasks,
    retailer: str = Query(default="all", pattern="^(all|walmart|target|home_depot)$"),
    db: Session = Depends(get_db),
):
    """Trigger a manual scan in the background. Returns immediately."""
    from app.services.scheduler_service import run_arbitrage_scan
    background_tasks.add_task(run_arbitrage_scan, retailer=retailer)
    return {"message": f"Scan started for: {retailer}", "status": "running"}


@router.get("/deals")
def list_deals(
    retailer: Optional[str] = Query(default=None),
    min_margin: Optional[float] = Query(default=None),
    min_score: Optional[int] = Query(default=None),
    status: Optional[str] = Query(default=None),
    starred: Optional[bool] = Query(default=None),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0),
    db: Session = Depends(get_db),
):
    query = db.query(ArbitrageDeal)

    if retailer:
        query = query.filter(ArbitrageDeal.retailer == retailer)
    if min_margin is not None:
        query = query.filter(ArbitrageDeal.margin_pct >= min_margin)
    if min_score is not None:
        query = query.filter(ArbitrageDeal.ai_score >= min_score)
    if status:
        query = query.filter(ArbitrageDeal.status == status)
    if starred is not None:
        query = query.filter(ArbitrageDeal.is_starred == starred)

    total = query.count()
    deals = query.order_by(ArbitrageDeal.id.desc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "deals": [d.to_dict() for d in deals],
    }


@router.get("/deals/{deal_id}")
def get_deal(deal_id: int, db: Session = Depends(get_db)):
    deal = db.get(ArbitrageDeal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    return deal.to_dict()


@router.put("/deals/{deal_id}/star")
def toggle_star(deal_id: int, db: Session = Depends(get_db)):
    deal = db.get(ArbitrageDeal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    deal.is_starred = not deal.is_starred
    db.commit()
    return {"id": deal_id, "is_starred": deal.is_starred}


@router.put("/deals/{deal_id}/status")
def update_status(deal_id: int, body: StatusUpdate, db: Session = Depends(get_db)):
    valid = {"new", "saved", "purchased", "listed", "archived"}
    if body.status not in valid:
        raise HTTPException(status_code=400, detail=f"Status must be one of: {valid}")
    deal = db.get(ArbitrageDeal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    deal.status = body.status
    db.commit()
    return {"id": deal_id, "status": deal.status}


@router.put("/deals/{deal_id}/notes")
def update_notes(deal_id: int, body: NotesUpdate, db: Session = Depends(get_db)):
    deal = db.get(ArbitrageDeal, deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    deal.notes = body.notes
    db.commit()
    return {"id": deal_id, "notes": deal.notes}


@router.get("/scans")
def list_scans(limit: int = 20, db: Session = Depends(get_db)):
    scans = db.query(ScanRun).order_by(ScanRun.id.desc()).limit(limit).all()
    return [s.to_dict() for s in scans]


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    from sqlalchemy import func

    by_retailer = (
        db.query(ArbitrageDeal.retailer, func.count(ArbitrageDeal.id))
        .group_by(ArbitrageDeal.retailer)
        .all()
    )
    by_status = (
        db.query(ArbitrageDeal.status, func.count(ArbitrageDeal.id))
        .group_by(ArbitrageDeal.status)
        .all()
    )
    avg_margin = db.query(func.avg(ArbitrageDeal.margin_pct)).filter(ArbitrageDeal.margin_pct != None).scalar()

    return {
        "by_retailer": {r: c for r, c in by_retailer},
        "by_status": {s: c for s, c in by_status},
        "avg_margin_pct": round((avg_margin or 0) * 100, 1),
    }
