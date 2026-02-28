import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.listing import Listing

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/listings", tags=["listings"])


class CreateListingRequest(BaseModel):
    amazon_asin: str
    price: float
    condition: str = "New"
    quantity: int = 1
    sku: Optional[str] = None
    deal_id: Optional[int] = None


class UpdateListingRequest(BaseModel):
    title: Optional[str] = None
    bullet_points: Optional[list[str]] = None
    description: Optional[str] = None
    keywords: Optional[list[str]] = None
    price: Optional[float] = None
    condition: Optional[str] = None
    quantity: Optional[int] = None
    sku: Optional[str] = None


@router.get("/")
def list_listings(
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(Listing)
    if status:
        query = query.filter(Listing.status == status)
    listings = query.order_by(Listing.id.desc()).limit(limit).all()
    return [l.to_dict() for l in listings]


@router.post("/")
def create_listing(body: CreateListingRequest, db: Session = Depends(get_db)):
    from app.services.listing_service import create_draft
    listing = create_draft(
        db,
        asin=body.amazon_asin,
        price=body.price,
        condition=body.condition,
        quantity=body.quantity,
        sku=body.sku,
        deal_id=body.deal_id,
    )
    return listing.to_dict()


@router.get("/{listing_id}")
def get_listing(listing_id: int, db: Session = Depends(get_db)):
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing.to_dict()


@router.put("/{listing_id}")
def update_listing(listing_id: int, body: UpdateListingRequest, db: Session = Depends(get_db)):
    import json
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")

    if body.title is not None:
        listing.title = body.title
    if body.bullet_points is not None:
        listing.bullet_points = json.dumps(body.bullet_points)
    if body.description is not None:
        listing.description = body.description
    if body.keywords is not None:
        listing.keywords = json.dumps(body.keywords)
    if body.price is not None:
        listing.price = body.price
    if body.condition is not None:
        listing.condition = body.condition
    if body.quantity is not None:
        listing.quantity = body.quantity
    if body.sku is not None:
        listing.sku = body.sku

    db.commit()
    db.refresh(listing)
    return listing.to_dict()


@router.post("/{listing_id}/generate-content")
def generate_content(listing_id: int, db: Session = Depends(get_db)):
    from app.services.listing_service import generate_content as svc_generate
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    listing = svc_generate(db, listing)
    return listing.to_dict()


@router.post("/{listing_id}/submit")
def submit_listing(listing_id: int, db: Session = Depends(get_db)):
    from app.services.listing_service import submit_listing as svc_submit
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    if listing.status not in ("draft", "error"):
        raise HTTPException(status_code=400, detail="Only draft or error listings can be submitted")
    listing = svc_submit(db, listing)
    return listing.to_dict()


@router.delete("/{listing_id}")
def delete_listing(listing_id: int, db: Session = Depends(get_db)):
    listing = db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    if listing.status in ("submitted", "live"):
        raise HTTPException(status_code=400, detail="Cannot delete a submitted or live listing")
    db.delete(listing)
    db.commit()
    return {"deleted": True}
