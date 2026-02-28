"""
Arbitrage scanning service.
Orchestrates: retailer scrapers → Amazon PA-API → margin calc → Claude scoring → DB storage.
"""
import json
import logging
import time
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session
from app.models.deal import ArbitrageDeal
from app.models.scan_run import ScanRun
from app.scrapers.base import RetailerProduct
from app.config import settings

logger = logging.getLogger(__name__)

# Amazon FBA referral fee rates by category (simplified)
REFERRAL_FEES: dict[str, float] = {
    "Electronics": 0.08,
    "Camera": 0.08,
    "Computers": 0.08,
    "Video Games": 0.15,
    "Toys": 0.15,
    "Baby": 0.15,
    "Home": 0.15,
    "Kitchen": 0.15,
    "Tools": 0.12,
    "Sports": 0.15,
    "Clothing": 0.17,
    "Shoes": 0.15,
    "Health": 0.15,
    "Beauty": 0.15,
    "Grocery": 0.08,
    "Office": 0.15,
    "Books": 0.15,
    "default": 0.15,
}

# FBA fulfillment fee baseline for standard-size item (lb ~1)
FBA_FULFILLMENT_BASE = 3.22

# Per-unit FBA fee additions for heavier items (rough estimate)
FBA_WEIGHT_SURCHARGE = 0.10  # per additional oz over 16oz

# Minimum 25% margin to flag as viable
MIN_MARGIN = settings.MIN_MARGIN_THRESHOLD


def calculate_margin(
    retailer_price: float,
    amazon_price: float,
    category: Optional[str] = None,
) -> dict:
    """
    Calculate estimated Amazon FBA profit margin.
    Returns dict with gross_profit, margin_pct, referral_fee, fba_fee, viable.
    """
    if not amazon_price or amazon_price <= 0:
        return {
            "gross_profit": None,
            "margin_pct": None,
            "referral_fee": None,
            "fba_fee": None,
            "viable": False,
        }

    # Pick referral rate by category
    ref_rate = REFERRAL_FEES.get("default", 0.15)
    if category:
        for cat_key, rate in REFERRAL_FEES.items():
            if cat_key.lower() in category.lower():
                ref_rate = rate
                break

    referral_fee = amazon_price * ref_rate
    fba_fee = FBA_FULFILLMENT_BASE

    gross_profit = amazon_price - retailer_price - referral_fee - fba_fee
    margin_pct = gross_profit / amazon_price

    return {
        "gross_profit": round(gross_profit, 2),
        "margin_pct": round(margin_pct, 4),
        "referral_fee": round(referral_fee, 2),
        "fba_fee": round(fba_fee, 2),
        "viable": margin_pct >= MIN_MARGIN,
    }


def run_scan(db: Session, retailer: str = "all") -> ScanRun:
    """
    Main scan entry point. Runs scrapers, enriches with Amazon data, stores deals.
    retailer: 'all' | 'walmart' | 'target' | 'home_depot'
    """
    scan_run = ScanRun(
        retailer=retailer,
        started_at=datetime.now(timezone.utc).isoformat(),
        status="running",
    )
    db.add(scan_run)
    db.commit()
    db.refresh(scan_run)

    total_scanned = 0
    total_deals = 0

    retailers_to_scan = _resolve_retailers(retailer)

    for retailer_name in retailers_to_scan:
        try:
            scanned, deals = _scan_retailer(db, scan_run.id, retailer_name)
            total_scanned += scanned
            total_deals += deals
        except Exception as e:
            logger.error("Retailer scan failed for %s: %s", retailer_name, e)

    scan_run.items_scanned = total_scanned
    scan_run.deals_found = total_deals
    scan_run.completed_at = datetime.now(timezone.utc).isoformat()
    scan_run.status = "completed"
    db.commit()
    db.refresh(scan_run)

    logger.info(
        "Scan %d complete: %d items scanned, %d viable deals found",
        scan_run.id, total_scanned, total_deals,
    )
    return scan_run


def _resolve_retailers(retailer: str) -> list[str]:
    if retailer == "all":
        return ["walmart", "target", "home_depot"]
    return [retailer]


def _scan_retailer(db: Session, scan_run_id: int, retailer_name: str) -> tuple[int, int]:
    """Scrape one retailer and create deals. Returns (scanned, deals_found)."""
    from app.scrapers.walmart import WalmartScraper
    from app.scrapers.target import TargetScraper
    from app.scrapers.home_depot import HomeDepotScraper

    scraper_map = {
        "walmart": WalmartScraper,
        "target": TargetScraper,
        "home_depot": HomeDepotScraper,
    }

    ScraperClass = scraper_map.get(retailer_name)
    if not ScraperClass:
        raise ValueError(f"Unknown retailer: {retailer_name}")

    logger.info("Scanning %s...", retailer_name)
    with ScraperClass() as scraper:
        products = scraper.get_clearance_items(max_items=50)

    logger.info("  %s: fetched %d products", retailer_name, len(products))

    deals_found = 0
    for product in products:
        deal = _process_product(db, scan_run_id, product)
        if deal:
            deals_found += 1
            # Throttle PA-API calls (1 req/sec limit)
            time.sleep(1.1)

    return len(products), deals_found


def _process_product(db: Session, scan_run_id: int, product: RetailerProduct) -> Optional[ArbitrageDeal]:
    """Look up Amazon data, calculate margin, score with Claude, save deal."""
    from app.amazon import pa_api
    from app.services import claude_service

    # Amazon lookup by UPC if available
    amazon_data = None
    if product.upc and settings.pa_api_configured():
        amazon_data = pa_api.lookup_by_upc(product.upc)

    # Calculate margin
    amazon_price = amazon_data.get("price") if amazon_data else None
    margin_info = calculate_margin(product.retailer_sale_price, amazon_price, product.category)

    # Skip if margin is below threshold and we have Amazon price data
    if amazon_price and not margin_info["viable"]:
        logger.debug("Skipping %s — margin %.1f%% below threshold", product.product_name, (margin_info.get("margin_pct") or 0) * 100)
        return None

    # Build deal dict for Claude
    deal_dict = {
        "product_name": product.product_name,
        "category": product.category,
        "retailer_sale_price": product.retailer_sale_price,
        "retailer_original_price": product.retailer_original_price,
        "amazon_current_price": amazon_price,
        "margin_pct": margin_info.get("margin_pct"),
        "amazon_sales_rank": amazon_data.get("sales_rank") if amazon_data else None,
        "amazon_review_count": amazon_data.get("review_count") if amazon_data else None,
        "amazon_rating": amazon_data.get("rating") if amazon_data else None,
        "amazon_num_sellers": None,
    }

    # Claude analysis
    ai_result = {"score": 50, "analysis": "Configure ANTHROPIC_API_KEY for AI analysis.", "risks": []}
    if settings.ANTHROPIC_API_KEY:
        ai_result = claude_service.analyze_deal(deal_dict)

    # Build affiliate URL
    amazon_url = None
    if amazon_data:
        amazon_url = amazon_data.get("url")
    elif product.upc:
        amazon_url = f"https://www.amazon.com/s?k={product.upc}&tag={settings.AMAZON_AFFILIATE_TAG}"

    deal = ArbitrageDeal(
        scan_run_id=scan_run_id,
        retailer=product.retailer,
        product_name=product.product_name,
        upc=product.upc,
        model_number=product.model_number,
        category=product.category,
        retailer_image_url=product.retailer_image_url,
        retailer_original_price=product.retailer_original_price,
        retailer_sale_price=product.retailer_sale_price,
        retailer_url=product.retailer_url,
        amazon_asin=amazon_data.get("asin") if amazon_data else None,
        amazon_title=amazon_data.get("title") if amazon_data else None,
        amazon_current_price=amazon_price,
        amazon_url=amazon_url,
        amazon_sales_rank=amazon_data.get("sales_rank") if amazon_data else None,
        amazon_review_count=amazon_data.get("review_count") if amazon_data else None,
        amazon_rating=amazon_data.get("rating") if amazon_data else None,
        estimated_fba_fees=margin_info.get("fba_fee"),
        estimated_referral_fee=margin_info.get("referral_fee"),
        gross_profit=margin_info.get("gross_profit"),
        margin_pct=margin_info.get("margin_pct"),
        ai_analysis=ai_result.get("analysis"),
        ai_score=ai_result.get("score"),
        ai_risks=json.dumps(ai_result.get("risks", [])),
    )

    db.add(deal)
    db.commit()
    db.refresh(deal)
    return deal
