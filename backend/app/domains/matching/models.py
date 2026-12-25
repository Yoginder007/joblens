from datetime import datetime

from sqlalchemy import DateTime, Float, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class VectorScale(Base):
    """What the numbers of a model mean, measured on our own jobs (see vectors.py)."""

    __tablename__ = "vector_scales"

    model: Mapped[str] = mapped_column(String(80), primary_key=True)
    # Typical similarity of a job and a person from another profession …
    unrelated: Mapped[float] = mapped_column(Float, nullable=False)
    # … and of a job and somebody whose résumé reads like the posting itself.
    ideal: Mapped[float] = mapped_column(Float, nullable=False)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
