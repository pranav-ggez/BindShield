from sqlalchemy import Column, Integer, String, Boolean, Float, DateTime
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()


class Profile(Base):
    __tablename__ = "profiles"

    id = Column(Integer, primary_key=True)
    bio = Column(String(300))
    website = Column(String(200))
    verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
