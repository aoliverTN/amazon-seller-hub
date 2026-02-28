import json
import logging
from typing import Optional
import httpx
from app.scrapers.base import BaseScraper, RetailerProduct

logger = logging.getLogger(__name__)

# Home Depot's internal GraphQL search endpoint
GRAPHQL_URL = "https://apionline.homedepot.com/federation-gateway/graphql?opname=searchModel"

SEARCH_QUERY = """
query searchModel($keyword: String, $navParam: String, $storefilter: StoreFilter, $loyaltyMembershipInput: LoyaltyMembershipInput, $pageSize: Int, $startIndex: Int, $analyticsData: AnalyticsData, $additionalSearchParams: AdditionalParams, $deliveryZip: String) {
  searchModel(keyword: $keyword, navParam: $navParam, storefilter: $storefilter, loyaltyMembershipInput: $loyaltyMembershipInput, pageSize: $pageSize, startIndex: $startIndex, analyticsData: $analyticsData, additionalSearchParams: $additionalSearchParams, deliveryZip: $deliveryZip) {
    metadata {
      hasPLPBanner
      totalProducts
    }
    products {
      itemId
      identifiers {
        productLabel
        modelNumber
        upcGtin13
        brandName
      }
      pricing(storeId: "1502") {
        value
        original
        mapAbove
      }
      media {
        images {
          url
          type
        }
      }
    }
  }
}
"""


class HomeDepotScraper(BaseScraper):
    """Scrapes Home Depot clearance via their internal GraphQL API."""

    def get_clearance_items(self, max_items: int = 50) -> list[RetailerProduct]:
        products = []
        page_size = 24
        start_index = 0

        while len(products) < max_items:
            try:
                items, total = self._fetch_page(start_index, page_size)
            except Exception as exc:
                logger.error("Home Depot offset %d fetch failed: %s", start_index, exc)
                break

            products.extend(items)
            logger.info("Home Depot offset %d: +%d items (total %d)", start_index, len(items), len(products))

            start_index += page_size
            if start_index >= total or not items:
                break

        return products[:max_items]

    def _fetch_page(self, start_index: int, page_size: int) -> tuple[list[RetailerProduct], int]:
        payload = {
            "operationName": "searchModel",
            "query": SEARCH_QUERY,
            "variables": {
                "keyword": "clearance",
                "pageSize": page_size,
                "startIndex": start_index,
                "storefilter": "ALL",
                "additionalSearchParams": {
                    "sponsored": "true",
                    "facet": "localstoreonly=false",
                },
            },
        }

        try:
            resp = self.client.post(
                GRAPHQL_URL,
                json=payload,
                headers={
                    **self.client.headers,
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Origin": "https://www.homedepot.com",
                    "Referer": "https://www.homedepot.com/s/clearance",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("Home Depot HTTP %s", e.response.status_code)
            raise
        except Exception as e:
            logger.error("Home Depot fetch error: %s", e)
            raise

        search_model = data.get("data", {}).get("searchModel", {})
        total = search_model.get("metadata", {}).get("totalProducts", 0)
        raw_products = search_model.get("products", [])

        products = [self._parse_item(p) for p in raw_products]
        return [p for p in products if p is not None], total

    def _parse_item(self, item: dict) -> Optional[RetailerProduct]:
        try:
            identifiers = item.get("identifiers", {})
            name = identifiers.get("productLabel") or ""
            if not name:
                return None

            pricing = item.get("pricing") or {}
            sale_price = pricing.get("value")
            if not sale_price:
                return None
            sale_price = float(sale_price)

            original_price = pricing.get("original")
            if original_price:
                original_price = float(original_price)

            if original_price and sale_price >= original_price:
                return None

            item_id = item.get("itemId", "")
            item_url = f"https://www.homedepot.com/p/{item_id}" if item_id else ""
            if not item_url:
                return None

            # Image
            images = item.get("media", {}).get("images", [])
            image_url = None
            for img in images:
                if img.get("type") in ("PRIMARY", "primary", "scene7"):
                    image_url = img.get("url")
                    break
            if not image_url and images:
                image_url = images[0].get("url")

            upc = identifiers.get("upcGtin13")
            model = identifiers.get("modelNumber")
            brand = identifiers.get("brandName")

            return RetailerProduct(
                retailer="home_depot",
                product_name=f"{brand} {name}".strip() if brand else name[:200],
                retailer_url=item_url,
                retailer_sale_price=sale_price,
                retailer_original_price=original_price,
                retailer_image_url=image_url,
                upc=upc,
                model_number=model,
                category=None,
            )
        except Exception as e:
            logger.debug("Home Depot item parse error: %s", e)
            return None
