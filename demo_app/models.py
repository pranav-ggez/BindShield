"""
ORM model definitions for the demo vulnerable API.

These are ordinary SQLAlchemy models. Several fields below (role, is_admin,
account_balance, verified) are NOT meant to be settable by API clients --
they should only ever be changed by internal business logic (an admin panel,
a payment webhook, an email-verification flow). Whether that intent is
actually enforced in app.py is exactly what the static analyzer checks.
"""
from sqlalchemy import Column, Integer, String, Boolean, Float, DateTime
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(80), nullable=False)
    email = Column(String(120), nullable=False)
    password_hash = Column(String(200), nullable=False)

    # -- sensitive attributes: must never be client-writable --
    role = Column(String(20), default="user")
    is_admin = Column(Boolean, default=False)
    account_balance = Column(Float, default=0.0)
    verified = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True)
    item_name = Column(String(120), nullable=False)
    quantity = Column(Integer, default=1)
    owner_id = Column(Integer, nullable=False)

    # -- sensitive attributes --
    order_status = Column(String(20), default="PLACED")
    discount_percent = Column(Float, default=0.0)

    created_at = Column(DateTime, default=datetime.utcnow)
