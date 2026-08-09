from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class CollectorConfig(Base, TimestampMixin):
    __tablename__ = "collector_config"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)

    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    max_entries_per_source: Mapped[int | None] = mapped_column(Integer, nullable=True)

    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
