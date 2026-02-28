import json
import logging
import re
from typing import Optional
from app.scrapers.base import BaseScraper, RetailerProduct

logger = logging.getLogger(__name__)

CLEARANCE_URL = (
    "https://www.walmart.com/search?q=clearance&sort=best_seller"
    "&facet=fulfillment_speed%3AShipping"
)

# Walmart also exposes a JSON search endpoint used by their Next.js frontend
SEARCH_API = (
    "https://www.walmart.com/search/api/preso?query=clearance"
    "&sort=best_seller&page={page}&affinityOverride=default"
)


class WalmartScraper(BaseScraper):
    """Scrapes Walmart clearance section by parsing __NEXT_DATA__ JSON."""

    def get_clearance_items(self, max_items: int = 50) -> list[RetailerProduct]:
        products = []
        page = 1

        while len(products) < max_items:
            try:
                items, total_pages = self._fetch_page(page)
            except Exception as exc:
                logger.error("Walmart page %d fetch failed: %s", page, exc)
                break

            products.extend(items)
            logger.info("Walmart page %d: +%d items (total %d)", page, len(items), len(products))

            if page >= total_pages or not items:
                break
            page += 1

        return products[:max_items]

    def _fetch_page(self, page: int) -> tuple[list[RetailerProduct], int]:
        """Fetch a single page. Returns (products, total_pages)."""
        url = f"https://www.walmart.com/search?q=clearance&sort=best_seller&page={page}"

        # Request as JSON (Walmart Next.js responds with JSON when Accept includes json)
        resp = self._get(
            url,
            headers={
                **self.client.headers,
                "Accept": "text/html,application/xhtml+xml,*/*",
            },
        )

        # Parse __NEXT_DATA__ embedded JSON
        match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', resp.text, re.DOTALL)
        if not match:
            logger.warning("Walmart: __NEXT_DATA__ not found on page %d", page)
            return [], 1

        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError as e:
            logger.error("Walmart: Failed to parse __NEXT_DATA__: %s", e)
            return [], 1

        # Navigate to items — path varies by Walmart version
        items_data = self._extract_items(data)
        total_pages = self._extract_total_pages(data)
        products = [self._parse_item(item) for item in items_data if item]
        return [p for p in products if p is not None], total_pages

    def _extract_items(self, data: dict) -> list:
        """Extract the items list from __NEXT_DATA__ structure."""
        try:
            # Try v1 path
            search = data["props"]["pageProps"]["initialData"]["searchResult"]
            return search.get("itemStacks", [{}])[0].get("items", [])
        except (KeyError, IndexError, TypeError):
            pass

        try:
            # Try v2 path
            return data["props"]["pageProps"]["initialData"]["items"]
        except (KeyError, TypeError):
            pass

        # Try to find items array anywhere in structure
        items = self._deep_find(data, "items")
        if items and isinstance(items, list):
            return items

        return []

    def _extract_total_pages(self, data: dict) -> int:
        try:
            pagination = data["props"]["pageProps"]["initialData"]["searchResult"]["paginationV2"]
            return pagination.get("maxPage", 1)
        except (KeyError, TypeError):
            return 1

    def _deep_find(self, obj, key: str, max_depth: int = 6):
        """Recursively search for a key in nested dicts/lists."""
        if max_depth == 0:
            return None
        if isinstance(obj, dict):
            if key in obj:
                return obj[key]
            for v in obj.values():
                result = self._deep_find(v, key, max_depth - 1)
                if result is not None:
                    return result
        elif isinstance(obj, list):
            for item in obj[:5]:  # limit list traversal
                result = self._deep_find(item, key, max_depth - 1)
                if result is not None:
                    return result
        return None

    def _parse_item(self, item: dict) -> Optional[RetailerProduct]:
        try:
            name = item.get("name") or item.get("title") or ""
            if not name:
                return None

            # Price extraction
            price_info = item.get("priceInfo") or item.get("price") or {}
            sale_price = self._extract_price(price_info, item)
            if not sale_price:
                return None

            original_price = self._extract_original_price(price_info, item)

            # Only return items that are actually on sale
            if original_price and sale_price >= original_price:
                return None

            # Build URL
            item_url = item.get("canonicalUrl") or item.get("url") or ""
            if item_url and not item_url.startswith("http"):
                item_url = f"https://www.walmart.com{item_url}"
            if not item_url:
                return None

            image_url = None
            image_info = item.get("image") or item.get("imageInfo") or {}
            if isinstance(image_info, dict):
                image_url = image_info.get("thumbnailUrl") or image_info.get("url")
            elif isinstance(image_info, str):
                image_url = image_info

            upc = item.get("upc") or item.get("upCs", [None])[0] if item.get("upCs") else None
            model = item.get("manufacturerModelNumber") or item.get("modelNumber")
            category = item.get("categoryPath") or item.get("category")

            return RetailerProduct(
                retailer="walmart",
                product_name=name[:200],
                retailer_url=item_url,
                retailer_sale_price=sale_price,
                retailer_original_price=original_price,
                retailer_image_url=image_url,
                upc=upc,
                model_number=model,
                category=category,
            )
        except Exception as e:
            logger.debug("Walmart item parse error: %s", e)
            return None

    def _extract_price(self, price_info: dict, item: dict) -> Optional[float]:
        for key in ("currentPrice", "price", "salePrice", "finalPrice"):
            val = price_info.get(key) or item.get(key)
            if val is not None:
                return float(val)
        return None

    def _extract_original_price(self, price_info: dict, item: dict) -> Optional[float]:
        for key in ("wasPrice", "listPrice", "comparisonPrice", "originalPrice", "regularPrice"):
            val = price_info.get(key) or item.get(key)
            if val is not None:
                return float(val)
        return None
