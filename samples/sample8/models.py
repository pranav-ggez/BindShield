from sqlalchemy import Column, Integer, String, Boolean, Float, DateTime
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    email = Column(String(120), nullable=False)
    display_name = Column(String(80))
    plan = Column(String(20), default="free")
    credit_limit = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
