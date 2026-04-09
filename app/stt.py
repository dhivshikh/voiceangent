"""
Speech-to-Text module using Faster-Whisper.
Supports Tamil and English with automatic language detection.
"""

import time
import asyncio
import logging
import tempfile
import os
import io
import wave
import base64

logger = logging.getLogger(__name__)

# Global model reference
_whisper_model = None


def load_whisper_model():
    """Load Faster-Whisper model (lazy initialization)."""
    global _whisper_model
    if _whisper_model is not None:
        return _whisper_model
    try:
        from faster_whisper import WhisperModel
        logger.info("Loading Faster-Whisper model (base)...")
        _whisper_model = WhisperModel(
            "base",
            device="cpu",
            compute_type="int8",
            download_root=os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "models"
            )
        )
        logger.info("Faster-Whisper model loaded successfully.")
        return _whisper_model
    except Exception as e:
        logger.error(f"Failed to load Whisper model: {e}")
        return None


async def transcribe_audio(audio_data: bytes, sample_rate: int = 8000) -> dict:
    """
    Transcribe audio bytes to text using Faster-Whisper.
    
    Returns:
        dict with keys: text, language, confidence, latency_ms
    """
    start_time = time.time()
    
    model = load_whisper_model()
    
    if model is None:
        # Fallback: return simulated transcription for demo
        return await _simulate_transcription(audio_data, start_time)
    
    try:
        # Write audio to temp WAV file
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = tmp.name
            # Create WAV file from raw audio
            with wave.open(tmp, 'wb') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)  # 16-bit
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_data)
        
        # Run transcription in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None,
            lambda: _run_transcription(model, tmp_path)
        )
        
        # Cleanup
        os.unlink(tmp_path)
        
        latency = (time.time() - start_time) * 1000
        result["latency_ms"] = round(latency, 1)
        return result
        
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        return {
            "text": "",
            "language": "en",
            "confidence": 0.0,
            "latency_ms": round((time.time() - start_time) * 1000, 1),
            "error": str(e)
        }


def _run_transcription(model, audio_path: str) -> dict:
    """Run Whisper transcription (blocking, meant for executor)."""
    segments, info = model.transcribe(
        audio_path,
        beam_size=3,
        language=None,  # Auto-detect
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=300),
    )
    
    text_parts = []
    for segment in segments:
        text_parts.append(segment.text.strip())
    
    full_text = " ".join(text_parts)
    detected_lang = info.language if info.language in ("en", "ta") else "en"
    
    return {
        "text": full_text,
        "language": detected_lang,
        "confidence": round(info.language_probability, 3),
    }


async def _simulate_transcription(audio_data: bytes, start_time: float) -> dict:
    """Simulate transcription for demo when Whisper is unavailable."""
    await asyncio.sleep(0.1)  # Simulate processing
    latency = (time.time() - start_time) * 1000
    return {
        "text": "[Demo mode - Whisper not loaded]",
        "language": "en",
        "confidence": 0.0,
        "latency_ms": round(latency, 1),
        "simulated": True
    }


def detect_language(text: str) -> str:
    """
    Detect if text is Tamil or English based on Unicode ranges.
    Tamil Unicode range: U+0B80 to U+0BFF
    """
    if not text:
        return "en"
    
    tamil_chars = sum(1 for c in text if '\u0B80' <= c <= '\u0BFF')
    total_alpha = sum(1 for c in text if c.isalpha())
    
    if total_alpha == 0:
        return "en"
    
    tamil_ratio = tamil_chars / total_alpha
    return "ta" if tamil_ratio > 0.3 else "en"


def decode_twilio_audio(payload: str) -> bytes:
    """Decode base64-encoded Twilio audio payload (mulaw 8kHz)."""
    return base64.b64decode(payload)
