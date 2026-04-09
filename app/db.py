"""
Database module — SQLite with SQLAlchemy async support.
Strict unique constraints for double-booking prevention.
"""

import os
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime, Float, Text,
    create_engine, UniqueConstraint, event
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from contextlib import contextmanager

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "bookings.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, echo=False, connect_args={"check_same_thread": False})

# Enable WAL mode for concurrent reads
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Booking(Base):
    """Restaurant booking with unique slot constraint to prevent double-booking."""
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slot = Column(String(50), unique=True, nullable=False)  # e.g., "2026-04-09_20:00"
    customer_name = Column(String(200), nullable=False)
    phone_number = Column(String(20), nullable=True)
    party_size = Column(Integer, default=2)
    language = Column(String(10), default="en")  # "en" or "ta"
    status = Column(String(20), default="confirmed")  # confirmed, cancelled
    created_at = Column(DateTime, default=datetime.utcnow)
    notes = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint('slot', name='uq_booking_slot'),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "slot": self.slot,
            "customer_name": self.customer_name,
            "phone_number": self.phone_number,
            "party_size": self.party_size,
            "language": self.language,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "notes": self.notes,
        }


class CallLog(Base):
    """Log of all voice interactions for dashboard display."""
    __tablename__ = "call_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_sid = Column(String(100), nullable=True)
    direction = Column(String(10), default="inbound")  # inbound, outbound
    language = Column(String(10), default="en")
    transcript = Column(Text, nullable=True)
    llm_response = Column(Text, nullable=True)
    booking_result = Column(String(50), nullable=True)  # booked, conflict, error
    stt_latency_ms = Column(Float, nullable=True)
    llm_latency_ms = Column(Float, nullable=True)
    tts_latency_ms = Column(Float, nullable=True)
    total_latency_ms = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String(20), default="active")  # active, completed

    def to_dict(self):
        return {
            "id": self.id,
            "call_sid": self.call_sid,
            "direction": self.direction,
            "language": self.language,
            "transcript": self.transcript,
            "llm_response": self.llm_response,
            "booking_result": self.booking_result,
            "stt_latency_ms": self.stt_latency_ms,
            "llm_latency_ms": self.llm_latency_ms,
            "tts_latency_ms": self.tts_latency_ms,
            "total_latency_ms": self.total_latency_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "status": self.status,
        }


def init_db():
    """Create all tables."""
    Base.metadata.create_all(bind=engine)


@contextmanager
def get_db() -> Session:
    """Provide a transactional scope around a series of operations."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
