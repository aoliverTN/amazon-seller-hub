import logging
from typing import Optional
import httpx
from app.scrapers.base import BaseScraper, RetailerProduct

logger = logging.getLogger(__name__)

# Target's RedSky search API (used internally by target.com)
REDSKY_URL = (
    "https://redsky.target.com/redsky_aggregations/v1/web/plp_search_v2"
    "?keyword=clearance&channel=WEB&count={count}&offset={offset}"
    "&default_purchasability_filter=true&include_dmc_dmr=true"
    "&pricing_store_id=3991&scheduled_delivery_store_id=3991"
    "&store_ids=3991&visitor_id=01234567890123456789012345678901"
    "&page=%2Fs%2Fclearance&platform=desktop"
)


class TargetScraper(BaseScraper):
    """Scrapes Target clearance via their internal RedSky search API."""

    def get_clearance_items(self, max_items: int = 50) -> list[RetailerProduct]:
        products = []
        page_size = 24
        offset = 0

        while len(products) < max_items:
            try:
                items, total = self._fetch_page(offset, page_size)
            except Exception as exc:
                logger.error("Target offset %d fetch failed: %s", offset, exc)
                break

            products.extend(items)
            logger.info("Target offset %d: +%d items (total %d)", offset, len(items), len(products))

            offset += page_size
            if offset >= total or not items:
                break

        return products[:max_items]

    def _fetch_page(self, offset: int, count: int) -> tuple[list[RetailerProduct], int]:
        url = REDSKY_URL.format(count=count, offset=offset)
        try:
            resp = self.client.get(
                url,
                headers={
                    **self.client.headers,
                    "Accept": "application/json",
                    "Origin": "https://www.target.com",
                    "Referer": "https://www.target.com/",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("Target HTTP %s: %s", e.response.status_code, url)
            raise
        except Exception as e:
            logger.error("Target fetch error: %s", e)
            raise

        search_response = data.get("data", {}).get("search", {})
        total_results = search_response.get("total_results", 0)
        raw_products = search_response.get("products", [])

        products = [self._parse_item(p) for p in raw_products]
        return [p for p in products if p is not None], total_results

    def _parse_item(self, item: dict) -> Optional[RetailerProduct]:
        try:
            item_data = item.get("item", {})
            product_desc = item_data.get("product_description", {})
            enrichment = item_data.get("enrichment", {})
            price_data = item.get("price", {})

            name = product_desc.get("title") or ""
            if not name:
                return None

            # Sale price
            sale_price = None
            for key in ("current_retail", "sale_price", "reg_retail"):
                val = price_data.get(key)
                if val is not None:
                    sale_price = float(val)
                    break
            if not sale_price:
                return None

            # Original price
            original_price = None
            for key in ("reg_retail", "list_price", "original_price"):
                val = price_data.get(key)
                if val is not None:
                    original_price = float(val)
                    break

            if original_price and sale_price >= original_price:
                return None

            # URL
            tcin = item_data.get("tcin", "")
            url_slug = enrichment.get("buy_url") or ""
            if url_slug and not url_slug.startswith("http"):
                item_url = f"https://www.target.com{url_slug}"
            elif url_slug:
                item_url = url_slug
            else:
                item_url = f"https://www.target.com/p/-/A-{tcin}"

            # Image
            image_url = enrichment.get("images", {}).get("primary_image_url")

            # UPC / Model
            upc = item_data.get("primary_barcode") or item_data.get("barcode_list", [None])[0]
            model = item_data.get("mfr_part_num")
            category = item_data.get("category", {}).get("name") if isinstance(item_data.get("category"), dict) else None

            return RetailerProduct(
                retailer="target",
                product_name=name[:200],
                retailer_url=item_url,
                retailer_sale_price=sale_price,
                retailer_original_price=original_price,
                retailer_image_url=image_url,
                upc=str(upc) if upc else None,
                model_number=model,
                category=category,
            )
        except Exception as e:
            logger.debug("Target item parse error: %s", e)
            return None
