"""
SQLAlchemy DeclarativeBase.
All ORM models import from here — keeps circular imports impossible.
"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
