"""
Amazon Selling Partner API (SP-API) integration.
Handles listing creation and management.

Setup instructions:
1. Go to https://sellercentral.amazon.com/apps/manage
2. Create a new app → Developer profile
3. Copy LWA Client ID and Client Secret to .env
4. Generate a Refresh Token via the OAuth flow at:
   https://sellercentral.amazon.com/apps/authorize/consent?application_id=YOUR_APP_ID
5. Add Seller ID and Marketplace ID to .env

Required .env keys:
  AMAZON_SP_API_REFRESH_TOKEN
  AMAZON_SP_API_CLIENT_ID
  AMAZON_SP_API_CLIENT_SECRET
  AMAZON_SELLER_ID
  AMAZON_MARKETPLACE_ID=ATVPDKIKX0DER  (US)
"""
import logging
from typing import Optional
import httpx
from app.config import settings

logger = logging.getLogger(__name__)

LWA_TOKEN_URL = "https://api.amazon.com/auth/o2/token"
SP_API_BASE = "https://sellingpartnerapi-na.amazon.com"

_cached_token: Optional[dict] = None


def _get_access_token() -> str:
    """Exchange refresh token for access token (cached)."""
    global _cached_token
    import time

    if _cached_token and _cached_token.get("expires_at", 0) > time.time() + 60:
        return _cached_token["access_token"]

    resp = httpx.post(
        LWA_TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": settings.AMAZON_SP_API_REFRESH_TOKEN,
            "client_id": settings.AMAZON_SP_API_CLIENT_ID,
            "client_secret": settings.AMAZON_SP_API_CLIENT_SECRET,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()

    import time as _time
    _cached_token = {
        "access_token": data["access_token"],
        "expires_at": _time.time() + data.get("expires_in", 3600),
    }
    return _cached_token["access_token"]


def create_listing(
    asin: str,
    sku: str,
    price: float,
    quantity: int,
    condition: str = "New",
) -> dict:
    """
    Submit a listing to Amazon via SP-API Listings Items API.
    Returns SP-API response dict.
    Raises ValueError if SP-API is not configured.
    """
    if not settings.sp_api_configured():
        raise ValueError(
            "SP-API not configured. See app/amazon/sp_api.py for setup instructions."
        )

    try:
        access_token = _get_access_token()
    except Exception as e:
        raise RuntimeError(f"Failed to get SP-API access token: {e}") from e

    seller_id = settings.AMAZON_SELLER_ID
    marketplace_id = settings.AMAZON_MARKETPLACE_ID

    # Map condition string to SP-API condition type
    condition_map = {
        "New": "new_new",
        "Used - Like New": "used_like_new",
        "Used - Very Good": "used_very_good",
        "Used - Good": "used_good",
        "Used - Acceptable": "used_acceptable",
    }
    condition_type = condition_map.get(condition, "new_new")

    payload = {
        "productType": "PRODUCT",
        "requirements": "LISTING",
        "attributes": {
            "merchant_suggested_asin": [{"value": asin, "marketplace_id": marketplace_id}],
            "condition_type": [{"value": condition_type, "marketplace_id": marketplace_id}],
            "item_package_quantity": [{"value": quantity, "marketplace_id": marketplace_id}],
            "purchasable_offer": [
                {
                    "currency": "USD",
                    "our_price": [{"schedule": [{"value_with_tax": price}]}],
                    "marketplace_id": marketplace_id,
                }
            ],
        },
    }

    url = f"{SP_API_BASE}/listings/2021-08-01/items/{seller_id}/{sku}"
    headers = {
        "x-amz-access-token": access_token,
        "x-amz-marketplace": marketplace_id,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    resp = httpx.put(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()


def get_listing(sku: str) -> Optional[dict]:
    """Fetch current listing status for a SKU."""
    if not settings.sp_api_configured():
        return None

    try:
        access_token = _get_access_token()
        seller_id = settings.AMAZON_SELLER_ID
        marketplace_id = settings.AMAZON_MARKETPLACE_ID

        url = f"{SP_API_BASE}/listings/2021-08-01/items/{seller_id}/{sku}"
        resp = httpx.get(
            url,
            headers={
                "x-amz-access-token": access_token,
                "x-amz-marketplace": marketplace_id,
            },
            params={"marketplaceIds": marketplace_id},
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.error("SP-API get listing failed for SKU %s: %s", sku, e)
        return None
