import json
from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey
from app.database import Base
from datetime import datetime, timezone


class Listing(Base):
    __tablename__ = "listings"

    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("arbitrage_deals.id"), nullable=True)

    amazon_asin = Column(String, nullable=False)
    title = Column(String, nullable=True)
    bullet_points = Column(Text, nullable=True)   # JSON array of 5 strings
    description = Column(Text, nullable=True)
    keywords = Column(Text, nullable=True)        # JSON array

    price = Column(Float, nullable=True)
    condition = Column(String, default="New")     # New|Used - Like New|Used - Good|...
    quantity = Column(Integer, default=1)
    sku = Column(String, nullable=True)

    status = Column(String, default="draft")      # draft|submitted|live|error
    error_message = Column(Text, nullable=True)

    created_at = Column(String, default=lambda: datetime.now(timezone.utc).isoformat())
    submitted_at = Column(String, nullable=True)

    def bullets_list(self) -> list:
        if not self.bullet_points:
            return []
        try:
            return json.loads(self.bullet_points)
        except Exception:
            return [self.bullet_points]

    def keywords_list(self) -> list:
        if not self.keywords:
            return []
        try:
            return json.loads(self.keywords)
        except Exception:
            return []

    def to_dict(self):
        return {
            "id": self.id,
            "deal_id": self.deal_id,
            "amazon_asin": self.amazon_asin,
            "title": self.title,
            "bullet_points": self.bullets_list(),
            "description": self.description,
            "keywords": self.keywords_list(),
            "price": self.price,
            "condition": self.condition,
            "quantity": self.quantity,
            "sku": self.sku,
            "status": self.status,
            "error_message": self.error_message,
            "created_at": self.created_at,
            "submitted_at": self.submitted_at,
        }
