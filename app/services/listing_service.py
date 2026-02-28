"""Listing creation and management service."""
import json
import logging
from sqlalchemy.orm import Session
from app.models.listing import Listing
from app.models.deal import ArbitrageDeal
from app.config import settings

logger = logging.getLogger(__name__)


def create_draft(
    db: Session,
    asin: str,
    price: float,
    condition: str = "New",
    quantity: int = 1,
    sku: str = None,
    deal_id: int = None,
) -> Listing:
    """Create a listing draft (not yet submitted to Amazon)."""
    if not sku:
        import uuid
        sku = f"ARB-{uuid.uuid4().hex[:8].upper()}"

    # Pre-fill title from Amazon data if available
    title = None
    if settings.pa_api_configured():
        from app.amazon import pa_api
        amazon_data = pa_api.lookup_by_asin(asin)
        if amazon_data:
            title = amazon_data.get("title")

    listing = Listing(
        deal_id=deal_id,
        amazon_asin=asin,
        title=title,
        price=price,
        condition=condition,
        quantity=quantity,
        sku=sku,
        status="draft",
    )
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return listing


def generate_content(db: Session, listing: Listing) -> Listing:
    """Use Claude to fill title, bullet points, description, keywords."""
    from app.services import claude_service

    # Gather product info
    product_info = {
        "asin": listing.amazon_asin,
        "title": listing.title or "",
        "price": listing.price or 0,
        "condition": listing.condition,
        "category": None,
        "brand": None,
        "features": None,
    }

    # Pull extra info from linked deal if available
    if listing.deal_id:
        deal = db.get(ArbitrageDeal, listing.deal_id)
        if deal:
            product_info["category"] = deal.category
            product_info["features"] = deal.product_name

    content = claude_service.generate_listing_content(product_info)

    listing.title = content.get("title") or listing.title
    listing.bullet_points = json.dumps(content.get("bullet_points", []))
    listing.description = content.get("description")
    listing.keywords = json.dumps(content.get("keywords", []))

    db.commit()
    db.refresh(listing)
    return listing


def submit_listing(db: Session, listing: Listing) -> Listing:
    """Submit a draft listing to Amazon via SP-API."""
    from app.amazon import sp_api

    if not settings.sp_api_configured():
        listing.status = "error"
        listing.error_message = (
            "SP-API not configured. See app/amazon/sp_api.py for setup instructions."
        )
        db.commit()
        return listing

    try:
        result = sp_api.create_listing(
            asin=listing.amazon_asin,
            sku=listing.sku,
            price=listing.price,
            quantity=listing.quantity,
            condition=listing.condition,
        )

        from datetime import datetime, timezone
        listing.status = "submitted"
        listing.submitted_at = datetime.now(timezone.utc).isoformat()
        listing.error_message = None
        logger.info("Listing %d submitted for ASIN %s (SKU %s)", listing.id, listing.amazon_asin, listing.sku)
    except Exception as e:
        listing.status = "error"
        listing.error_message = str(e)
        logger.error("Listing submission failed for %d: %s", listing.id, e)

    db.commit()
    db.refresh(listing)
    return listing
