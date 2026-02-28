from sqlalchemy import Column, String
from app.database import Base
from datetime import datetime, timezone


class AppConfig(Base):
    __tablename__ = "app_config"

    key = Column(String, primary_key=True)
    value = Column(String, nullable=True)
    updated_at = Column(String, default=lambda: datetime.now(timezone.utc).isoformat())
