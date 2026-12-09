from sqlalchemy import Column, Integer, String, Boolean, Float, DateTime
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True)
    title = Column(String(120), nullable=False)
    description = Column(String(500))
    status = Column(String(20), default="OPEN")
    assignee_id = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
