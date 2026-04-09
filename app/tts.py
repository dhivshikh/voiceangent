"""
Text-to-Speech module using Edge TTS.
Supports natural Tamil and English voices.
"""

import os
import time
import asyncio
import logging
import tempfile
import base64
import hashlib

logger = logging.getLogger(__name__)

# Voice mappings for natural-sounding TTS
VOICE_MAP = {
    "en": "en-IN-NeerjaExpressiveNeural",   # Indian English female
    "en-male": "en-IN-PrabhatNeural",        # Indian English male
    "ta": "ta-IN-PallaviNeural",             # Tamil female
    "ta-male": "ta-IN-ValluvarNeural",       # Tamil male
}

# Cache directory for TTS output
CACHE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "tts_cache"
)
os.makedirs(CACHE_DIR, exist_ok=True)


async def synthesize_speech(
    text: str,
    language: str = "en",
    voice_gender: str = "female",
    output_format: str = "audio-24khz-48kbitrate-mono-mp3"
) -> dict:
    """
    Synthesize speech from text using Edge TTS.
    
    Args:
        text: Text to speak
        language: "en" or "ta"
        voice_gender: "female" or "male"
        output_format: Audio format
        
    Returns:
        dict with: audio_base64, audio_path, latency_ms, voice_used
    """
    start_time = time.time()
    
    # Select voice
    voice_key = f"{language}-{voice_gender}" if voice_gender == "male" else language
    voice = VOICE_MAP.get(voice_key, VOICE_MAP["en"])
    
    # Check cache
    cache_key = hashlib.md5(f"{text}:{voice}".encode()).hexdigest()
    cache_path = os.path.join(CACHE_DIR, f"{cache_key}.mp3")
    
    if os.path.exists(cache_path):
        with open(cache_path, "rb") as f:
            audio_data = f.read()
        latency = (time.time() - start_time) * 1000
        return {
            "audio_base64": base64.b64encode(audio_data).decode(),
            "audio_path": cache_path,
            "latency_ms": round(latency, 1),
            "voice_used": voice,
            "cached": True
        }
    
    try:
        import edge_tts
        
        communicate = edge_tts.Communicate(text, voice)
        
        # Collect audio chunks
        audio_chunks = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
        
        audio_data = b"".join(audio_chunks)
        
        # Cache the result
        with open(cache_path, "wb") as f:
            f.write(audio_data)
        
        latency = (time.time() - start_time) * 1000
        
        return {
            "audio_base64": base64.b64encode(audio_data).decode(),
            "audio_path": cache_path,
            "latency_ms": round(latency, 1),
            "voice_used": voice,
            "cached": False
        }
        
    except Exception as e:
        logger.error(f"TTS synthesis error: {e}")
        latency = (time.time() - start_time) * 1000
        return {
            "audio_base64": "",
            "audio_path": "",
            "latency_ms": round(latency, 1),
            "voice_used": voice,
            "error": str(e)
        }


async def generate_twilio_audio(text: str, language: str = "en") -> str:
    """
    Generate audio suitable for Twilio playback.
    Returns the path to the generated MP3 file.
    """
    result = await synthesize_speech(text, language)
    return result.get("audio_path", "")


async def list_available_voices(language: str = None) -> list:
    """List available Edge TTS voices, optionally filtered by language."""
    try:
        import edge_tts
        voices = await edge_tts.list_voices()
        if language:
            lang_prefix = {"en": "en-IN", "ta": "ta-IN"}.get(language, language)
            voices = [v for v in voices if v["Locale"].startswith(lang_prefix)]
        return voices
    except Exception as e:
        logger.error(f"Failed to list voices: {e}")
        return []
