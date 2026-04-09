"""
WebSocket handler for Twilio Media Streams and dashboard live updates.
Core pipeline: Audio → STT → LLM → Booking → TTS → Response
"""

import json
import time
import asyncio
import logging
import base64
import os
from typing import Set
from datetime import date

from fastapi import WebSocket, WebSocketDisconnect

RESTAURANT_NAME = os.getenv("RESTAURANT_NAME", "Spice Garden")
DEFAULT_LANGUAGE = "ta" if os.getenv("DEFAULT_LANGUAGE", "tamil").lower().startswith("ta") else "en"

from .stt import transcribe_audio, detect_language, decode_twilio_audio
from .llm import llm_processor
from .tts import synthesize_speech
from .booking import booking_manager, call_logger
from .prompts import get_conflict_prompt, get_success_prompt

logger = logging.getLogger(__name__)

# Connected dashboard clients for live updates
dashboard_clients: Set[WebSocket] = set()

# Active call states
active_calls: dict = {}


async def broadcast_to_dashboard(event: dict):
    """Send real-time updates to all connected dashboard clients."""
    message = json.dumps(event, ensure_ascii=False)
    disconnected = set()
    for client in dashboard_clients:
        try:
            await client.send_text(message)
        except Exception:
            disconnected.add(client)
    dashboard_clients -= disconnected


async def handle_twilio_websocket(websocket: WebSocket):
    """
    Handle Twilio Media Stream WebSocket connection.
    Implements the full voice pipeline.
    """
    await websocket.accept()
    
    call_sid = None
    stream_sid = None
    audio_buffer = bytearray()
    language = DEFAULT_LANGUAGE
    call_start = time.time()
    
    logger.info("🔌 Twilio WebSocket connected")
    
    try:
        async for message in websocket.iter_text():
            data = json.loads(message)
            event_type = data.get("event")
            
            if event_type == "connected":
                logger.info("📡 Twilio stream connected")
                
            elif event_type == "start":
                call_sid = data["start"].get("callSid", f"call_{int(time.time())}")
                stream_sid = data["start"].get("streamSid", "")
                active_calls[call_sid] = {
                    "status": "connected",
                    "language": "detecting...",
                    "start_time": time.time()
                }
                
                logger.info(f"📞 Call started: {call_sid}")
                
                # Broadcast to dashboard
                await broadcast_to_dashboard({
                    "type": "call_start",
                    "call_sid": call_sid,
                    "timestamp": time.time()
                })
                
                # Send initial greeting
                await _send_greeting(websocket, call_sid, stream_sid)
                
            elif event_type == "media":
                # Accumulate audio chunks
                payload = data["media"]["payload"]
                audio_data = decode_twilio_audio(payload)
                audio_buffer.extend(audio_data)
                
                # Process when we have enough audio (~2 seconds of 8kHz mulaw)
                if len(audio_buffer) >= 16000:
                    await _process_audio_pipeline(
                        websocket, call_sid, stream_sid,
                        bytes(audio_buffer), language
                    )
                    audio_buffer.clear()
                    
            elif event_type == "stop":
                logger.info(f"📴 Call ended: {call_sid}")
                if call_sid in active_calls:
                    del active_calls[call_sid]
                llm_processor.clear_conversation(call_sid)
                
                await broadcast_to_dashboard({
                    "type": "call_end",
                    "call_sid": call_sid,
                    "duration": time.time() - call_start
                })
                
    except WebSocketDisconnect:
        logger.info(f"🔌 WebSocket disconnected: {call_sid}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        if call_sid and call_sid in active_calls:
            del active_calls[call_sid]


async def _send_greeting(websocket: WebSocket, call_sid: str, stream_sid: str):
    """Send initial greeting via TTS."""
    greeting_en = f"Welcome to {RESTAURANT_NAME}! How may I help you with a reservation today?"
    
    tts_result = await synthesize_speech(greeting_en, "en")
    
    if tts_result.get("audio_base64"):
        # Send audio to Twilio
        media_message = {
            "event": "media",
            "streamSid": stream_sid,
            "media": {
                "payload": tts_result["audio_base64"]
            }
        }
        await websocket.send_text(json.dumps(media_message))
    
    await broadcast_to_dashboard({
        "type": "agent_response",
        "call_sid": call_sid,
        "message": greeting_en,
        "language": "en",
        "tts_latency_ms": tts_result.get("latency_ms", 0)
    })


async def _process_audio_pipeline(
    websocket: WebSocket,
    call_sid: str,
    stream_sid: str,
    audio_data: bytes,
    current_language: str
):
    """
    Full pipeline: STT → LLM → Booking → TTS → Response
    """
    pipeline_start = time.time()
    
    # ── Step 1: Speech-to-Text ──
    await broadcast_to_dashboard({
        "type": "pipeline_stage",
        "call_sid": call_sid,
        "stage": "stt",
        "status": "processing"
    })
    
    stt_result = await transcribe_audio(audio_data)
    transcript = stt_result.get("text", "").strip()
    
    if not transcript:
        return
    
    detected_language = stt_result.get("language", current_language)
    if detect_language(transcript) == "ta":
        detected_language = "ta"
    
    # Update active call state
    if call_sid in active_calls:
        active_calls[call_sid]["language"] = detected_language
    
    await broadcast_to_dashboard({
        "type": "transcript",
        "call_sid": call_sid,
        "text": transcript,
        "language": detected_language,
        "stt_latency_ms": stt_result.get("latency_ms", 0),
        "confidence": stt_result.get("confidence", 0)
    })
    
    # ── Step 2: LLM Processing ──
    await broadcast_to_dashboard({
        "type": "pipeline_stage",
        "call_sid": call_sid,
        "stage": "llm",
        "status": "processing"
    })
    
    llm_result = await llm_processor.process_transcript(
        call_sid, transcript, detected_language
    )
    
    await broadcast_to_dashboard({
        "type": "llm_response",
        "call_sid": call_sid,
        "response": llm_result,
        "llm_latency_ms": llm_result.get("latency_ms", 0)
    })
    
    # ── Step 3: Booking Logic ──
    response_message = llm_result.get("message", "")
    booking_result_type = None
    
    if llm_result.get("ready_to_book"):
        extracted = llm_result.get("extracted", {})
        booking_date = extracted.get("date") or date.today().isoformat()
        booking_time = extracted.get("time")
        party_size = extracted.get("party_size", 2)
        customer_name = extracted.get("customer_name", "Guest")
        
        if booking_time:
            await broadcast_to_dashboard({
                "type": "pipeline_stage",
                "call_sid": call_sid,
                "stage": "booking",
                "status": "processing",
                "details": {
                    "date": booking_date,
                    "time": booking_time,
                    "party_size": party_size
                }
            })
            
            result = booking_manager.try_book(
                date_str=booking_date,
                time_str=booking_time,
                customer_name=customer_name,
                party_size=party_size,
                language=detected_language
            )
            
            if result["success"]:
                booking_result_type = "confirmed"
                response_message = get_success_prompt(
                    detected_language, booking_date, booking_time, party_size
                )
                
                await broadcast_to_dashboard({
                    "type": "booking_success",
                    "call_sid": call_sid,
                    "booking": result["booking"],
                    "slot": result["slot"]
                })
            else:
                booking_result_type = "conflict"
                alternative = result.get("alternative", "")
                response_message = get_conflict_prompt(
                    detected_language, booking_date, booking_time, alternative
                )
                
                # Feed conflict back to LLM
                llm_processor.add_booking_result(
                    call_sid, response_message, detected_language
                )
                
                await broadcast_to_dashboard({
                    "type": "booking_conflict",
                    "call_sid": call_sid,
                    "requested_slot": result["slot"],
                    "alternative": alternative,
                    "message": response_message
                })
    
    # ── Step 4: Text-to-Speech ──
    await broadcast_to_dashboard({
        "type": "pipeline_stage",
        "call_sid": call_sid,
        "stage": "tts",
        "status": "processing"
    })
    
    tts_result = await synthesize_speech(response_message, detected_language)
    
    # Send audio back to Twilio
    if tts_result.get("audio_base64") and stream_sid:
        media_message = {
            "event": "media",
            "streamSid": stream_sid,
            "media": {
                "payload": tts_result["audio_base64"]
            }
        }
        try:
            await websocket.send_text(json.dumps(media_message))
        except Exception as e:
            logger.error(f"Failed to send TTS audio: {e}")
    
    # ── Step 5: Calculate total latency ──
    total_latency = (time.time() - pipeline_start) * 1000
    
    await broadcast_to_dashboard({
        "type": "pipeline_complete",
        "call_sid": call_sid,
        "agent_message": response_message,
        "language": detected_language,
        "booking_result": booking_result_type,
        "latency": {
            "stt_ms": stt_result.get("latency_ms", 0),
            "llm_ms": llm_result.get("latency_ms", 0),
            "tts_ms": tts_result.get("latency_ms", 0),
            "total_ms": round(total_latency, 1)
        }
    })
    
    # Log to database
    call_logger.log_call_event(
        call_sid=call_sid,
        language=detected_language,
        transcript=transcript,
        llm_response=response_message,
        booking_result=booking_result_type,
        stt_latency=stt_result.get("latency_ms"),
        llm_latency=llm_result.get("latency_ms"),
        tts_latency=tts_result.get("latency_ms"),
        total_latency=round(total_latency, 1)
    )


async def handle_dashboard_websocket(websocket: WebSocket):
    """Handle dashboard WebSocket connections for live updates."""
    await websocket.accept()
    dashboard_clients.add(websocket)
    
    logger.info(f"📊 Dashboard client connected ({len(dashboard_clients)} total)")
    
    # Send current state
    await websocket.send_text(json.dumps({
        "type": "init",
        "active_calls": dict(active_calls),
        "bookings": booking_manager.get_all_bookings(),
        "recent_logs": call_logger.get_recent_logs(20)
    }))
    
    try:
        while True:
            # Keep connection alive, listen for dashboard commands
            data = await websocket.receive_text()
            command = json.loads(data)
            
            if command.get("action") == "get_bookings":
                await websocket.send_text(json.dumps({
                    "type": "bookings_update",
                    "bookings": booking_manager.get_all_bookings()
                }))
            elif command.get("action") == "get_available_slots":
                date_str = command.get("date", date.today().isoformat())
                slots = booking_manager.get_available_slots(date_str)
                await websocket.send_text(json.dumps({
                    "type": "available_slots",
                    "date": date_str,
                    "slots": slots
                }))
                
    except WebSocketDisconnect:
        dashboard_clients.discard(websocket)
        logger.info(f"📊 Dashboard client disconnected ({len(dashboard_clients)} remaining)")
    except Exception as e:
        dashboard_clients.discard(websocket)
        logger.error(f"Dashboard WS error: {e}")


async def handle_demo_websocket(websocket: WebSocket):
    """
    Handle demo simulation WebSocket — simulates two callers for hackathon demo.
    No actual phone call needed.
    """
    await websocket.accept()
    logger.info("🎭 Demo simulation WebSocket connected")
    
    try:
        while True:
            data = await websocket.receive_text()
            command = json.loads(data)
            
            if command.get("action") == "simulate_call":
                call_id = command.get("call_id", "demo_1")
                text = command.get("text", "")
                language = command.get("language", "en")
                
                await _simulate_call_pipeline(
                    websocket, call_id, text, language
                )
            
            elif command.get("action") == "simulate_demo_sequence":
                await _run_full_demo_sequence(websocket)
                
    except WebSocketDisconnect:
        logger.info("🎭 Demo simulation disconnected")


async def _simulate_call_pipeline(
    websocket: WebSocket,
    call_id: str,
    text: str,
    language: str
):
    """Simulate the full pipeline with text input instead of audio."""
    pipeline_start = time.time()
    
    # Update active calls
    active_calls[call_id] = {
        "status": "active",
        "language": language,
        "start_time": time.time()
    }
    
    # Broadcast transcript
    await broadcast_to_dashboard({
        "type": "transcript",
        "call_sid": call_id,
        "text": text,
        "language": language,
        "stt_latency_ms": 120,  # Simulated
        "confidence": 0.95
    })
    
    # LLM processing
    llm_result = await llm_processor.process_transcript(
        call_id, text, language
    )
    
    await broadcast_to_dashboard({
        "type": "llm_response",
        "call_sid": call_id,
        "response": llm_result,
        "llm_latency_ms": llm_result.get("latency_ms", 0)
    })
    
    # Booking if ready
    response_message = llm_result.get("message", "")
    booking_result_type = None
    
    if llm_result.get("ready_to_book"):
        extracted = llm_result.get("extracted", {})
        booking_date = extracted.get("date") or date.today().isoformat()
        booking_time = extracted.get("time")
        party_size = extracted.get("party_size", 2)
        customer_name = extracted.get("customer_name", "Guest")
        
        if booking_time:
            result = booking_manager.try_book(
                date_str=booking_date,
                time_str=booking_time,
                customer_name=customer_name,
                party_size=party_size,
                language=language
            )
            
            if result["success"]:
                booking_result_type = "confirmed"
                response_message = get_success_prompt(
                    language, booking_date, booking_time, party_size
                )
                await broadcast_to_dashboard({
                    "type": "booking_success",
                    "call_sid": call_id,
                    "booking": result["booking"],
                    "slot": result["slot"]
                })
            else:
                booking_result_type = "conflict"
                alternative = result.get("alternative", "")
                response_message = get_conflict_prompt(
                    language, booking_date, booking_time, alternative
                )
                await broadcast_to_dashboard({
                    "type": "booking_conflict",
                    "call_sid": call_id,
                    "requested_slot": result["slot"],
                    "alternative": alternative,
                    "message": response_message
                })
    
    # TTS
    tts_result = await synthesize_speech(response_message, language)
    
    total_latency = (time.time() - pipeline_start) * 1000
    
    # Send result back to demo client
    await websocket.send_text(json.dumps({
        "type": "demo_result",
        "call_id": call_id,
        "transcript": text,
        "agent_response": response_message,
        "language": language,
        "booking_result": booking_result_type,
        "audio_base64": tts_result.get("audio_base64", ""),
        "latency": {
            "stt_ms": 120,
            "llm_ms": llm_result.get("latency_ms", 0),
            "tts_ms": tts_result.get("latency_ms", 0),
            "total_ms": round(total_latency, 1)
        }
    }, ensure_ascii=False))
    
    # Complete pipeline broadcast
    await broadcast_to_dashboard({
        "type": "pipeline_complete",
        "call_sid": call_id,
        "agent_message": response_message,
        "language": language,
        "booking_result": booking_result_type,
        "latency": {
            "stt_ms": 120,
            "llm_ms": llm_result.get("latency_ms", 0),
            "tts_ms": tts_result.get("latency_ms", 0),
            "total_ms": round(total_latency, 1)
        }
    })
    
    # Log
    call_logger.log_call_event(
        call_sid=call_id,
        language=language,
        transcript=text,
        llm_response=response_message,
        booking_result=booking_result_type,
        stt_latency=120,
        llm_latency=llm_result.get("latency_ms"),
        tts_latency=tts_result.get("latency_ms"),
        total_latency=round(total_latency, 1)
    )


async def _run_full_demo_sequence(websocket: WebSocket):
    """Run the full hackathon demo sequence automatically."""
    today = date.today().isoformat()
    
    demo_steps = [
        # Demo 1: Tamil booking at 8 PM
        {
            "call_id": "tamil_caller_1",
            "text": "வணக்கம், இன்று இரவு 8 மணிக்கு 4 பேருக்கு ஒரு மேஜை வேண்டும்",
            "language": "ta",
            "delay": 0
        },
        # Demo 2: Second caller tries same slot (English)
        {
            "call_id": "english_caller_2",
            "text": "Hi, I'd like to book a table for 2 people at 8 PM tonight please",
            "language": "en",
            "delay": 3
        },
        # Demo 3: Second caller accepts alternative
        {
            "call_id": "english_caller_2",
            "text": "Yes, 8:30 PM works perfectly. Please book that for me.",
            "language": "en",
            "delay": 3
        }
    ]
    
    await websocket.send_text(json.dumps({
        "type": "demo_sequence_start",
        "total_steps": len(demo_steps)
    }))
    
    for i, step in enumerate(demo_steps):
        if step["delay"] > 0:
            await asyncio.sleep(step["delay"])
        
        await websocket.send_text(json.dumps({
            "type": "demo_step",
            "step": i + 1,
            "total": len(demo_steps),
            "call_id": step["call_id"],
            "language": step["language"]
        }))
        
        await _simulate_call_pipeline(
            websocket,
            step["call_id"],
            step["text"],
            step["language"]
        )
    
    await websocket.send_text(json.dumps({
        "type": "demo_sequence_complete",
        "bookings": booking_manager.get_all_bookings()
    }))
