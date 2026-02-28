import logging
import httpx
from abc import ABC, abstractmethod
from typing import Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


@dataclass
class RetailerProduct:
    """Normalized product data from any retailer."""
    retailer: str
    product_name: str
    retailer_url: str
    retailer_sale_price: float
    retailer_original_price: Optional[float] = None
    retailer_image_url: Optional[str] = None
    upc: Optional[str] = None
    model_number: Optional[str] = None
    category: Optional[str] = None
    extra: dict = field(default_factory=dict)


class BaseScraper(ABC):
    """Abstract base class for all retailer scrapers."""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout
        self.client = httpx.Client(
            headers=BROWSER_HEADERS,
            timeout=timeout,
            follow_redirects=True,
        )

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _get(self, url: str, **kwargs) -> httpx.Response:
        try:
            resp = self.client.get(url, **kwargs)
            resp.raise_for_status()
            return resp
        except httpx.HTTPStatusError as e:
            logger.error("HTTP %s for %s", e.response.status_code, url)
            raise
        except httpx.RequestError as e:
            logger.error("Request error for %s: %s", url, e)
            raise

    @abstractmethod
    def get_clearance_items(self, max_items: int = 50) -> list[RetailerProduct]:
        """Return a list of clearance/sale products."""
        ...
