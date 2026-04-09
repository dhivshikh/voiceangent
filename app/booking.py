"""
Booking logic module — handles reservation CRUD with double-booking prevention.
"""

import logging
from datetime import datetime, timedelta
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from .db import Booking, CallLog, get_db

logger = logging.getLogger(__name__)


class BookingManager:
    """Manages restaurant bookings with conflict detection."""
    
    SLOT_DURATION_MINUTES = 30
    RESTAURANT_OPEN = 11  # 11 AM
    RESTAURANT_CLOSE = 23  # 11 PM
    
    def create_slot_key(self, date_str: str, time_str: str) -> str:
        """Create unique slot key from date and time. E.g., '2026-04-09_20:00'"""
        return f"{date_str}_{time_str}"
    
    def try_book(
        self,
        date_str: str,
        time_str: str,
        customer_name: str,
        party_size: int = 2,
        phone_number: str = None,
        language: str = "en",
        notes: str = None,
    ) -> dict:
        """
        Attempt to create a booking. Returns result with status.
        
        Returns:
            dict with: success, message, booking (if success), 
                       alternative (if conflict), slot
        """
        slot_key = self.create_slot_key(date_str, time_str)
        
        with get_db() as db:
            try:
                booking = Booking(
                    slot=slot_key,
                    customer_name=customer_name,
                    phone_number=phone_number,
                    party_size=party_size,
                    language=language,
                    status="confirmed",
                    notes=notes,
                )
                db.add(booking)
                db.flush()  # Force the constraint check
                
                logger.info(f"✅ Booking confirmed: {slot_key} for {customer_name}")
                
                return {
                    "success": True,
                    "message": f"Booking confirmed for {party_size} at {time_str} on {date_str}",
                    "booking": booking.to_dict(),
                    "slot": slot_key,
                    "conflict": False
                }
                
            except IntegrityError:
                db.rollback()
                logger.warning(f"⚠️ Booking conflict: {slot_key} already taken!")
                
                # Find nearest available slot
                alternative = self._find_alternative(db, date_str, time_str)
                
                return {
                    "success": False,
                    "message": f"Slot {time_str} on {date_str} is already booked",
                    "slot": slot_key,
                    "conflict": True,
                    "alternative": alternative,
                    "alternative_slot": self.create_slot_key(date_str, alternative) if alternative else None
                }
    
    def _find_alternative(self, db, date_str: str, time_str: str) -> str:
        """Find the nearest available 30-min slot."""
        try:
            hour, minute = map(int, time_str.split(":"))
            base_time = datetime(2026, 1, 1, hour, minute)
            
            # Check slots forward and backward
            for offset in range(1, 20):
                # Try forward
                forward = base_time + timedelta(minutes=self.SLOT_DURATION_MINUTES * offset)
                if forward.hour < self.RESTAURANT_CLOSE:
                    forward_str = forward.strftime("%H:%M")
                    forward_key = self.create_slot_key(date_str, forward_str)
                    existing = db.query(Booking).filter(
                        Booking.slot == forward_key,
                        Booking.status == "confirmed"
                    ).first()
                    if not existing:
                        return forward_str
                
                # Try backward
                backward = base_time - timedelta(minutes=self.SLOT_DURATION_MINUTES * offset)
                if backward.hour >= self.RESTAURANT_OPEN:
                    backward_str = backward.strftime("%H:%M")
                    backward_key = self.create_slot_key(date_str, backward_str)
                    existing = db.query(Booking).filter(
                        Booking.slot == backward_key,
                        Booking.status == "confirmed"
                    ).first()
                    if not existing:
                        return backward_str
            
            return None  # No slots available
        except Exception as e:
            logger.error(f"Error finding alternative: {e}")
            return None
    
    def get_all_bookings(self) -> list:
        """Get all confirmed bookings."""
        with get_db() as db:
            bookings = db.query(Booking).filter(
                Booking.status == "confirmed"
            ).order_by(Booking.created_at.desc()).all()
            return [b.to_dict() for b in bookings]

    def find_booking(
        self,
        date_str: str,
        time_str: str,
        customer_name: str = None,
        phone_number: str = None,
    ) -> dict | None:
        """Find a confirmed booking using slot plus optional caller identity."""
        slot_key = self.create_slot_key(date_str, time_str)
        with get_db() as db:
            booking = self._find_booking_record(
                db,
                slot_key=slot_key,
                customer_name=customer_name,
                phone_number=phone_number,
            )
            return booking.to_dict() if booking else None
    
    def cancel_booking(self, slot_key: str) -> bool:
        """Cancel a booking by slot key."""
        with get_db() as db:
            booking = db.query(Booking).filter(Booking.slot == slot_key).first()
            if booking:
                booking.status = "cancelled"
                return True
            return False

    def cancel_booking_by_details(
        self,
        date_str: str,
        time_str: str,
        customer_name: str = None,
        phone_number: str = None,
    ) -> dict:
        """Cancel a booking using slot plus optional identity checks."""
        slot_key = self.create_slot_key(date_str, time_str)
        with get_db() as db:
            booking = self._find_booking_record(
                db,
                slot_key=slot_key,
                customer_name=customer_name,
                phone_number=phone_number,
            )
            if not booking:
                return {
                    "success": False,
                    "message": "Booking not found",
                    "slot": slot_key,
                }

            booking.status = "cancelled"
            logger.info("Cancelled booking: %s", slot_key)
            return {
                "success": True,
                "message": f"Booking cancelled for {date_str} at {time_str}",
                "slot": slot_key,
                "booking": booking.to_dict(),
            }

    def reschedule_booking(
        self,
        existing_date: str,
        existing_time: str,
        new_date: str,
        new_time: str,
        customer_name: str = None,
        phone_number: str = None,
        language: str = "en",
        party_size: int = None,
        notes: str = None,
    ) -> dict:
        """Move an existing booking to a new slot if available."""
        old_slot = self.create_slot_key(existing_date, existing_time)
        new_slot = self.create_slot_key(new_date, new_time)

        with get_db() as db:
            booking = self._find_booking_record(
                db,
                slot_key=old_slot,
                customer_name=customer_name,
                phone_number=phone_number,
            )
            if not booking:
                return {
                    "success": False,
                    "message": "Existing booking not found",
                    "slot": old_slot,
                    "not_found": True,
                }

            if old_slot == new_slot:
                return {
                    "success": True,
                    "message": "Booking already matches requested slot",
                    "old_slot": old_slot,
                    "new_slot": new_slot,
                    "booking": booking.to_dict(),
                }

            existing_target = db.query(Booking).filter(
                Booking.slot == new_slot,
                Booking.status == "confirmed",
                Booking.id != booking.id,
            ).first()
            if existing_target:
                alternative = self._find_alternative(db, new_date, new_time)
                return {
                    "success": False,
                    "message": "Requested reschedule slot is already booked",
                    "old_slot": old_slot,
                    "new_slot": new_slot,
                    "conflict": True,
                    "alternative": alternative,
                }

            booking.slot = new_slot
            booking.language = language or booking.language
            if customer_name:
                booking.customer_name = customer_name
            if phone_number:
                booking.phone_number = phone_number
            if party_size:
                booking.party_size = party_size
            if notes:
                booking.notes = notes

            logger.info("Rescheduled booking: %s -> %s", old_slot, new_slot)
            return {
                "success": True,
                "message": f"Booking moved to {new_date} at {new_time}",
                "old_slot": old_slot,
                "new_slot": new_slot,
                "booking": booking.to_dict(),
            }
    
    def is_slot_available(self, date_str: str, time_str: str) -> bool:
        """Check if a specific slot is available."""
        slot_key = self.create_slot_key(date_str, time_str)
        with get_db() as db:
            existing = db.query(Booking).filter(
                Booking.slot == slot_key,
                Booking.status == "confirmed"
            ).first()
            return existing is None
    
    def get_available_slots(self, date_str: str) -> list:
        """Get all available slots for a given date."""
        with get_db() as db:
            booked = db.query(Booking.slot).filter(
                Booking.slot.like(f"{date_str}%"),
                Booking.status == "confirmed"
            ).all()
            booked_slots = {b.slot for b in booked}
            
            available = []
            hour = self.RESTAURANT_OPEN
            while hour < self.RESTAURANT_CLOSE:
                for minute in [0, 30]:
                    time_str = f"{hour:02d}:{minute:02d}"
                    slot_key = self.create_slot_key(date_str, time_str)
                    if slot_key not in booked_slots:
                        available.append(time_str)
                hour += 1
            
            return available

    def _find_booking_record(self, db, slot_key: str, customer_name: str = None, phone_number: str = None):
        """Find the most likely booking record for a caller."""
        candidates = db.query(Booking).filter(
            Booking.slot == slot_key,
            Booking.status == "confirmed",
        ).all()
        if not candidates:
            return None

        if phone_number:
            for candidate in candidates:
                if candidate.phone_number == phone_number:
                    return candidate

        if customer_name:
            normalized_name = customer_name.strip().lower()
            for candidate in candidates:
                if candidate.customer_name and candidate.customer_name.strip().lower() == normalized_name:
                    return candidate

            loose_match = db.query(Booking).filter(
                Booking.slot == slot_key,
                Booking.status == "confirmed",
                func.lower(Booking.customer_name) == normalized_name,
            ).first()
            if loose_match:
                return loose_match

        return candidates[0]


class CallLogger:
    """Manages call log entries for the dashboard."""
    
    def log_call_event(
        self,
        call_sid: str,
        language: str = "en",
        transcript: str = None,
        llm_response: str = None,
        booking_result: str = None,
        stt_latency: float = None,
        llm_latency: float = None,
        tts_latency: float = None,
        total_latency: float = None,
        status: str = "active"
    ) -> dict:
        """Log a call event to the database."""
        with get_db() as db:
            log = CallLog(
                call_sid=call_sid,
                language=language,
                transcript=transcript,
                llm_response=llm_response,
                booking_result=booking_result,
                stt_latency_ms=stt_latency,
                llm_latency_ms=llm_latency,
                tts_latency_ms=tts_latency,
                total_latency_ms=total_latency,
                status=status
            )
            db.add(log)
            db.flush()
            return log.to_dict()
    
    def get_recent_logs(self, limit: int = 50) -> list:
        """Get recent call logs."""
        with get_db() as db:
            logs = db.query(CallLog).order_by(
                CallLog.created_at.desc()
            ).limit(limit).all()
            return [l.to_dict() for l in logs]
    
    def get_active_calls(self) -> list:
        """Get currently active calls."""
        with get_db() as db:
            calls = db.query(CallLog).filter(
                CallLog.status == "active"
            ).all()
            return [c.to_dict() for c in calls]


# Global instances
booking_manager = BookingManager()
call_logger = CallLogger()
