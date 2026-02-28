from sqlalchemy import Column, Integer, String, Float, Text, Boolean, ForeignKey
from app.database import Base
from datetime import datetime, timezone


class ArbitrageDeal(Base):
    __tablename__ = "arbitrage_deals"

    id = Column(Integer, primary_key=True, index=True)
    scan_run_id = Column(Integer, ForeignKey("scan_runs.id"), nullable=True)

    # Retailer data
    retailer = Column(String, nullable=False)  # walmart|target|home_depot
    product_name = Column(String, nullable=False)
    upc = Column(String, nullable=True)
    model_number = Column(String, nullable=True)
    category = Column(String, nullable=True)
    retailer_image_url = Column(String, nullable=True)
    retailer_original_price = Column(Float, nullable=True)  # MSRP
    retailer_sale_price = Column(Float, nullable=False)      # clearance price
    retailer_url = Column(String, nullable=False)

    # Amazon data (populated by PA-API lookup)
    amazon_asin = Column(String, nullable=True)
    amazon_title = Column(String, nullable=True)
    amazon_current_price = Column(Float, nullable=True)
    amazon_url = Column(String, nullable=True)
    amazon_sales_rank = Column(Integer, nullable=True)
    amazon_review_count = Column(Integer, nullable=True)
    amazon_rating = Column(Float, nullable=True)
    amazon_num_sellers = Column(Integer, nullable=True)

    # Margin calculations
    estimated_fba_fees = Column(Float, nullable=True)
    estimated_referral_fee = Column(Float, nullable=True)
    gross_profit = Column(Float, nullable=True)
    margin_pct = Column(Float, nullable=True)   # 0.0 – 1.0

    # AI analysis
    ai_analysis = Column(Text, nullable=True)
    ai_score = Column(Integer, nullable=True)   # 0-100
    ai_risks = Column(Text, nullable=True)      # JSON array

    # User tracking
    status = Column(String, default="new")      # new|saved|purchased|listed|archived
    is_starred = Column(Boolean, default=False)
    notes = Column(Text, nullable=True)

    created_at = Column(String, default=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self):
        return {
            "id": self.id,
            "scan_run_id": self.scan_run_id,
            "retailer": self.retailer,
            "product_name": self.product_name,
            "upc": self.upc,
            "model_number": self.model_number,
            "category": self.category,
            "retailer_image_url": self.retailer_image_url,
            "retailer_original_price": self.retailer_original_price,
            "retailer_sale_price": self.retailer_sale_price,
            "retailer_url": self.retailer_url,
            "amazon_asin": self.amazon_asin,
            "amazon_title": self.amazon_title,
            "amazon_current_price": self.amazon_current_price,
            "amazon_url": self.amazon_url,
            "amazon_sales_rank": self.amazon_sales_rank,
            "amazon_review_count": self.amazon_review_count,
            "amazon_rating": self.amazon_rating,
            "amazon_num_sellers": self.amazon_num_sellers,
            "estimated_fba_fees": self.estimated_fba_fees,
            "estimated_referral_fee": self.estimated_referral_fee,
            "gross_profit": self.gross_profit,
            "margin_pct": self.margin_pct,
            "margin_pct_display": f"{(self.margin_pct or 0) * 100:.1f}%",
            "ai_analysis": self.ai_analysis,
            "ai_score": self.ai_score,
            "ai_risks": self.ai_risks,
            "status": self.status,
            "is_starred": bool(self.is_starred),
            "notes": self.notes,
            "created_at": self.created_at,
        }
