from sqlalchemy import Column, Integer, String, Text
from app.database import Base
from datetime import datetime, timezone


class ScanRun(Base):
    __tablename__ = "scan_runs"

    id = Column(Integer, primary_key=True, index=True)
    retailer = Column(String, nullable=False)  # all|walmart|target|home_depot
    started_at = Column(String, default=lambda: datetime.now(timezone.utc).isoformat())
    completed_at = Column(String, nullable=True)
    items_scanned = Column(Integer, default=0)
    deals_found = Column(Integer, default=0)
    status = Column(String, default="running")  # running|completed|failed
    error_message = Column(Text, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "retailer": self.retailer,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "items_scanned": self.items_scanned,
            "deals_found": self.deals_found,
            "status": self.status,
            "error_message": self.error_message,
        }
