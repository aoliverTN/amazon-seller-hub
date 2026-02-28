"""
Amazon Product Advertising API 5.0 integration.
Uses AWS SigV4 signing (built with hmac/hashlib — no boto3 required).

To enable: set AMAZON_PA_API_KEY, AMAZON_PA_API_SECRET in .env
Sign up at: https://affiliate-program.amazon.com/help/operating/api
"""
import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from typing import Optional
import httpx
from app.config import settings

logger = logging.getLogger(__name__)

REGION = "us-east-1"
SERVICE = "ProductAdvertisingAPI"
HOST = "webservices.amazon.com"
PATH = "/paapi5/searchitems"
GET_ITEMS_PATH = "/paapi5/getitems"


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _get_signature_key(secret: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = _sign(("AWS4" + secret).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    k_signing = _sign(k_service, "aws4_request")
    return k_signing


def _build_signed_request(path: str, payload: dict) -> dict:
    """Build AWS SigV4 signed headers for PA-API request."""
    if not settings.pa_api_configured():
        raise ValueError("PA-API credentials not configured")

    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")

    body = json.dumps(payload, separators=(",", ":"))
    payload_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()

    canonical_headers = (
        f"content-encoding:amz-1.0\n"
        f"content-type:application/json; charset=utf-8\n"
        f"host:{HOST}\n"
        f"x-amz-date:{amz_date}\n"
        f"x-amz-target:com.amazon.paapi5.v1.ProductAdvertisingAPIv1.{_target_from_path(path)}\n"
    )
    signed_headers = "content-encoding;content-type;host;x-amz-date;x-amz-target"

    canonical_request = "\n".join([
        "POST",
        path,
        "",  # no query string
        canonical_headers,
        signed_headers,
        payload_hash,
    ])

    credential_scope = f"{date_stamp}/{REGION}/{SERVICE}/aws4_request"
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256",
        amz_date,
        credential_scope,
        hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
    ])

    signing_key = _get_signature_key(settings.AMAZON_PA_API_SECRET, date_stamp, REGION, SERVICE)
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    authorization = (
        f"AWS4-HMAC-SHA256 Credential={settings.AMAZON_PA_API_KEY}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )

    return {
        "Authorization": authorization,
        "x-amz-date": amz_date,
        "x-amz-target": f"com.amazon.paapi5.v1.ProductAdvertisingAPIv1.{_target_from_path(path)}",
        "content-encoding": "amz-1.0",
        "content-type": "application/json; charset=utf-8",
        "host": HOST,
    }


def _target_from_path(path: str) -> str:
    mapping = {
        PATH: "SearchItems",
        GET_ITEMS_PATH: "GetItems",
    }
    return mapping.get(path, "SearchItems")


def lookup_by_upc(upc: str) -> Optional[dict]:
    """
    Look up an Amazon product by UPC barcode.
    Returns dict with asin, title, price, sales_rank, reviews, rating, url
    or None if not found / not configured.
    """
    if not settings.pa_api_configured():
        logger.debug("PA-API not configured — skipping Amazon lookup")
        return None

    payload = {
        "Keywords": upc,
        "SearchIndex": "All",
        "PartnerTag": settings.AMAZON_AFFILIATE_TAG,
        "PartnerType": "Associates",
        "Marketplace": "www.amazon.com",
        "Resources": [
            "ItemInfo.Title",
            "Offers.Listings.Price",
            "BrowseNodeInfo.BrowseNodes.SalesRank",
            "CustomerReviews.Count",
            "CustomerReviews.StarRating",
        ],
    }

    try:
        headers = _build_signed_request(PATH, payload)
        resp = httpx.post(
            f"https://{HOST}{PATH}",
            headers=headers,
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        logger.error("PA-API UPC lookup failed for %s: %s", upc, e)
        return None

    items = data.get("SearchResult", {}).get("Items", [])
    if not items:
        return None

    item = items[0]
    return _parse_item(item)


def lookup_by_asin(asin: str) -> Optional[dict]:
    """Look up an Amazon product by ASIN."""
    if not settings.pa_api_configured():
        return None

    payload = {
        "ItemIds": [asin],
        "PartnerTag": settings.AMAZON_AFFILIATE_TAG,
        "PartnerType": "Associates",
        "Marketplace": "www.amazon.com",
        "Resources": [
            "ItemInfo.Title",
            "Offers.Listings.Price",
            "BrowseNodeInfo.BrowseNodes.SalesRank",
            "CustomerReviews.Count",
            "CustomerReviews.StarRating",
        ],
    }

    try:
        headers = _build_signed_request(GET_ITEMS_PATH, payload)
        resp = httpx.post(
            f"https://{HOST}{GET_ITEMS_PATH}",
            headers=headers,
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        logger.error("PA-API ASIN lookup failed for %s: %s", asin, e)
        return None

    items = data.get("ItemsResult", {}).get("Items", [])
    if not items:
        return None

    return _parse_item(items[0])


def _parse_item(item: dict) -> dict:
    asin = item.get("ASIN", "")
    title = item.get("ItemInfo", {}).get("Title", {}).get("DisplayValue", "")

    price = None
    listings = item.get("Offers", {}).get("Listings", [])
    if listings:
        price_info = listings[0].get("Price", {})
        price = price_info.get("Amount")

    sales_rank = None
    browse_nodes = item.get("BrowseNodeInfo", {}).get("BrowseNodes", [])
    for node in browse_nodes:
        rank = node.get("SalesRank")
        if rank:
            sales_rank = rank
            break

    reviews = item.get("CustomerReviews", {})
    review_count = reviews.get("Count")
    rating = reviews.get("StarRating", {}).get("Value") if isinstance(reviews.get("StarRating"), dict) else reviews.get("StarRating")

    affiliate_url = f"https://www.amazon.com/dp/{asin}?tag={settings.AMAZON_AFFILIATE_TAG}"

    return {
        "asin": asin,
        "title": title,
        "price": float(price) if price else None,
        "sales_rank": sales_rank,
        "review_count": review_count,
        "rating": float(rating) if rating else None,
        "url": affiliate_url,
    }
