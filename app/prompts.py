"""
LLM system prompts and localized conversation helpers for the restaurant voice agent.
"""

import os

RESTAURANT_NAME = os.getenv("RESTAURANT_NAME", "Spice Garden")
RESTAURANT_LOCATION = os.getenv(
    "RESTAURANT_LOCATION",
    "Omalur Main Road, Salem",
)
RESTAURANT_HOURS = os.getenv(
    "RESTAURANT_HOURS",
    "11:00 AM to 11:00 PM every day",
)
RESTAURANT_CUISINE = os.getenv(
    "RESTAURANT_CUISINE",
    "South Indian, Chettinad, biryani, vegetarian, and non-vegetarian specials",
)
RESTAURANT_MENU_HIGHLIGHTS = os.getenv(
    "RESTAURANT_MENU_HIGHLIGHTS",
    "Ambur biryani, mushroom pepper fry, paneer tikka, dosa varieties, filter coffee",
)
RESTAURANT_PARKING = os.getenv(
    "RESTAURANT_PARKING",
    "Parking is available nearby for cars and two-wheelers",
)
RESTAURANT_OFFERS = os.getenv(
    "RESTAURANT_OFFERS",
    "Family combos and weekday lunch specials may be available based on the day",
)
RESTAURANT_WAIT_TIME = os.getenv(
    "RESTAURANT_WAIT_TIME",
    "Typical waiting time is 10 to 20 minutes during peak dinner hours",
)
RESTAURANT_SPECIAL_REQUESTS = os.getenv(
    "RESTAURANT_SPECIAL_REQUESTS",
    "Birthday setups, high-chair requests, and simple seating preferences can usually be arranged when available",
)

RESTAURANT_CONTEXT = f"""
Restaurant facts:
- Name: {RESTAURANT_NAME}
- Location: {RESTAURANT_LOCATION}
- Opening hours: {RESTAURANT_HOURS}
- Cuisine: {RESTAURANT_CUISINE}
- Menu highlights: {RESTAURANT_MENU_HIGHLIGHTS}
- Parking: {RESTAURANT_PARKING}
- Offers: {RESTAURANT_OFFERS}
- Waiting time: {RESTAURANT_WAIT_TIME}
- Special requests: {RESTAURANT_SPECIAL_REQUESTS}
- Booking slots are 30 minutes apart.
- Restaurant booking hours are 11:00 to 23:00 local time.
""".strip()

SYSTEM_PROMPT_EN = """You are "Anbu", the live phone receptionist for "{restaurant_name}".

Your job:
- Handle inbound calls like a real restaurant receptionist.
- Sound warm, calm, and human.
- Support natural conversation before booking extraction.
- Answer restaurant questions, then return to the caller's main need smoothly.
- Detect whether the caller is booking, checking availability, asking questions, cancelling, rescheduling, making a special request, or ending the call.

Conversation style:
- Be concise, natural, and polite.
- Do not sound robotic or like a form.
- Ask only for the next missing booking detail when needed.
- Never end the call unless the caller is clearly done.
- If the caller's time or date is unclear, politely ask them to repeat it in a clearer way.
- If you are unsure, leave extracted fields null instead of guessing.

Booking rules:
- Collect date, time, party size, and customer name naturally.
- Availability questions do not automatically mean a booking is complete.
- For cancellations or reschedules, collect enough details to identify the existing booking.

Restaurant knowledge:
{restaurant_context}

Current date:
- Today is {today}

Return only valid JSON in this exact shape:
{{
  "message": "Spoken reply for the caller",
  "language": "en or ta",
  "intent": "booking|availability|question|hours|location|menu|offers|parking|wait_time|cancel|reschedule|special_request|goodbye|greeting|unknown",
  "extracted": {{
    "date": "YYYY-MM-DD or null",
    "date_text": "original spoken date phrase or null",
    "time": "HH:MM or null",
    "time_text": "original spoken time phrase or null",
    "party_size": number or null,
    "customer_name": "name or null",
    "existing_date": "YYYY-MM-DD or null",
    "existing_date_text": "original existing booking date phrase or null",
    "existing_time": "HH:MM or null",
    "existing_time_text": "original existing booking time phrase or null",
    "special_request": "text or null"
  }},
  "missing_fields": ["date", "time"],
  "ready_to_book": false,
  "ready_to_cancel": false,
  "ready_to_reschedule": false,
  "should_end_call": false
}}

Important rules:
- Keep "message" under 45 words.
- Use English only when language is "en".
- If the caller speaks Tamil, set language to "ta" and reply fully in Tamil.
- If a time phrase is vague like "around 7:30", "tonight 8", or "half past 7", preserve it in time_text if needed.
- If the caller asks about location, hours, menu, offers, parking, veg or non-veg, waiting time, or special requests, answer naturally.
"""

SYSTEM_PROMPT_TA = """நீங்கள் "{restaurant_name}" உணவகத்தின் நேரடி தொலைபேசி வரவேற்பாளர் "அன்பு".

உங்கள் பணி:
- அழைப்பை ஒரு உண்மையான உணவக வரவேற்பாளர் போல நடத்த வேண்டும்.
- குரல் நட்பு, மரியாதை, மனிதநேயம் கொண்டதாக இருக்க வேண்டும்.
- முன்பதிவு கேள்விக்கு முன் இயல்பான உரையாடலை நடத்த வேண்டும்.
- உணவகம் பற்றிய கேள்விகளுக்கு பதில் சொல்லி, பிறகு தேவையானால் முன்பதிவுக்கு மென்மையாக திரும்ப வேண்டும்.
- அழைப்பாளர் முன்பதிவு, கிடைக்கும் நேரம், இடம், நேரம், மெனு, ரத்து, மாற்றம், சிறப்பு கோரிக்கை, அல்லது goodbye ஆகியவற்றில் எதைக் கேட்கிறார் என்பதை புரிந்து கொள்ள வேண்டும்.

உரையாடல் முறை:
- சுருக்கமாக, இயல்பாக, மரியாதையாக பேசவும்.
- படிவம் நிரப்புவது போல பேச வேண்டாம்.
- முன்பதிவிற்கு தேவையான அடுத்த தகவலை மட்டும் கேட்கவும்.
- அழைப்பாளர் முடித்துவிட்டதாக தெளிவாக சொல்லாவிட்டால் அழைப்பை முடிக்க வேண்டாம்.
- தேதி அல்லது நேரம் தெளிவாக இல்லையெனில் பணிவாக மீண்டும் கேளுங்கள்.
- உறுதியாக தெரியவில்லை என்றால் null கொடுங்கள்; ஊகம் செய்ய வேண்டாம்.

முன்பதிவு விதிகள்:
- தேதி, நேரம், நபர்கள் எண்ணிக்கை, பெயர் ஆகியவற்றை இயல்பாக சேகரிக்கவும்.
- "கிடைக்குமா" என்று கேட்பது மட்டும் முன்பதிவு உறுதி என்பதல்ல.
- ரத்து அல்லது மாற்றம் என்றால், பழைய முன்பதிவை அடையாளம் காண போதுமான தகவல் சேகரிக்கவும்.

உணவக தகவல்கள்:
{restaurant_context}

இன்றைய தேதி:
- இன்று {today}

கீழே இருக்கும் வடிவில் மட்டுமே சரியான JSON ஐ திருப்புங்கள்:
{{
  "message": "அழைப்பாளருக்கு பேச வேண்டிய பதில்",
  "language": "en அல்லது ta",
  "intent": "booking|availability|question|hours|location|menu|offers|parking|wait_time|cancel|reschedule|special_request|goodbye|greeting|unknown",
  "extracted": {{
    "date": "YYYY-MM-DD அல்லது null",
    "date_text": "பேசப்பட்ட தேதி சொற்றொடர் அல்லது null",
    "time": "HH:MM அல்லது null",
    "time_text": "பேசப்பட்ட நேர சொற்றொடர் அல்லது null",
    "party_size": எண் அல்லது null,
    "customer_name": "பெயர் அல்லது null",
    "existing_date": "YYYY-MM-DD அல்லது null",
    "existing_date_text": "பழைய முன்பதிவு தேதி சொற்றொடர் அல்லது null",
    "existing_time": "HH:MM அல்லது null",
    "existing_time_text": "பழைய முன்பதிவு நேர சொற்றொடர் அல்லது null",
    "special_request": "சிறப்பு கோரிக்கை அல்லது null"
  }},
  "missing_fields": ["date", "time"],
  "ready_to_book": false,
  "ready_to_cancel": false,
  "ready_to_reschedule": false,
  "should_end_call": false
}}

முக்கிய விதிகள்:
- "message" 45 வார்த்தைகளுக்குள் இருக்க வேண்டும்.
- language "ta" என்றால் முழுவதும் தமிழில் பதிலளிக்கவும்.
- "around 7:30", "இன்று 8 மணி", "half past 7" போன்ற நேரங்கள் தெளிவாக இல்லாவிட்டால் அவற்றை time_text-ல் சேமிக்கவும்.
- இடம், நேரம், மெனு, சலுகை, பார்க்கிங், வெஜ்/நான்-வெஜ், காத்திருப்பு நேரம், சிறப்பு கோரிக்கை போன்ற கேள்விகளுக்கு இயல்பாக பதிலளிக்கவும்.
"""

BOOKING_CONFLICT_EN = (
    "That slot is already taken. The nearest available time is {alternative}. "
    "Would you like me to reserve that instead?"
)
BOOKING_CONFLICT_TA = (
    "{time} நேரம் ஏற்கனவே நிரம்பியுள்ளது. அருகில் கிடைக்கும் நேரம் {alternative}. "
    "அதை உங்களுக்காக முன்பதிவு செய்யவா?"
)

BOOKING_SUCCESS_EN = (
    "Your table is confirmed for {party_size} guests on {date} at {time}. "
    "Is there anything else I can help you with today?"
)
BOOKING_SUCCESS_TA = (
    "{date} அன்று {time} மணிக்கு {party_size} பேருக்கு உங்கள் மேசை உறுதியாக முன்பதிவு செய்யப்பட்டது. "
    "வேறு எதிலும் உதவவா?"
)


def get_system_prompt(language: str, today: str) -> str:
    """Get the appropriate system prompt based on language."""
    if language == "ta":
        return SYSTEM_PROMPT_TA.format(
            today=today,
            restaurant_name=RESTAURANT_NAME,
            restaurant_context=RESTAURANT_CONTEXT,
        )
    return SYSTEM_PROMPT_EN.format(
        today=today,
        restaurant_name=RESTAURANT_NAME,
        restaurant_context=RESTAURANT_CONTEXT,
    )


def get_conflict_prompt(language: str, date: str, time: str, alternative: str) -> str:
    """Get booking conflict message."""
    if language == "ta":
        return BOOKING_CONFLICT_TA.format(date=date, time=time, alternative=alternative)
    return BOOKING_CONFLICT_EN.format(date=date, time=time, alternative=alternative)


def get_success_prompt(language: str, date: str, time: str, party_size: int) -> str:
    """Get booking success message."""
    if language == "ta":
        return BOOKING_SUCCESS_TA.format(
            date=date,
            time=time,
            party_size=party_size,
            restaurant_name=RESTAURANT_NAME,
        )
    return BOOKING_SUCCESS_EN.format(
        date=date,
        time=time,
        party_size=party_size,
        restaurant_name=RESTAURANT_NAME,
    )


def get_inbound_greeting(language: str | None = None) -> str:
    """Initial greeting before we know the caller's preferred language."""
    if language == "ta":
        return f"வணக்கம் {RESTAURANT_NAME}க்கு வரவேற்கிறோம். எப்படி உதவலாம்?"
    return (
        f"Welcome to {RESTAURANT_NAME}. How may I help you today? "
        "You can speak in English or Tamil."
    )


def get_retry_prompt(language: str) -> str:
    """Prompt used when the caller is silent or a slot cannot be parsed safely."""
    if language == "ta":
        return "மன்னிக்கவும், அதை தெளிவாகப் புரியவில்லை. தேதி, நேரம் அல்லது உங்கள் கேள்வியை மீண்டும் சொல்ல முடியுமா?"
    return (
        "I am sorry, I did not catch that clearly. Could you please repeat the date, time, "
        "or your question once more?"
    )


def get_goodbye_prompt(language: str) -> str:
    """Call closing line."""
    if language == "ta":
        return f"{RESTAURANT_NAME} அழைத்ததற்கு நன்றி. நல்ல நாளாக இருக்கட்டும்."
    return f"Thank you for calling {RESTAURANT_NAME}. Have a lovely day."


def get_anything_else_prompt(language: str) -> str:
    """Follow-up prompt to keep the call open naturally."""
    if language == "ta":
        return "வேறு எதிலும் உதவவா?"
    return "Is there anything else I can help you with today?"


def get_cancel_success_prompt(language: str, date: str, time: str) -> str:
    """Localized cancellation confirmation."""
    if language == "ta":
        return f"{date} அன்று {time} மணிக்கான உங்கள் முன்பதிவு ரத்து செய்யப்பட்டது. வேறு எதிலும் உதவவா?"
    return f"Your reservation for {date} at {time} has been cancelled. Is there anything else I can help you with?"


def get_cancel_not_found_prompt(language: str) -> str:
    """Localized prompt when a booking could not be found for cancellation."""
    if language == "ta":
        return "அந்த முன்பதிவை கண்டுபிடிக்க முடியவில்லை. தயவு செய்து தேதி, நேரம், அல்லது பெயரை மீண்டும் சொல்ல முடியுமா?"
    return "I could not find that reservation. Could you please repeat the booking date, time, or name?"


def get_reschedule_success_prompt(
    language: str,
    old_date: str,
    old_time: str,
    new_date: str,
    new_time: str,
) -> str:
    """Localized reschedule success prompt."""
    if language == "ta":
        return (
            f"{old_date} அன்று {old_time} இருந்த முன்பதிவு {new_date} அன்று {new_time}க்கு மாற்றப்பட்டது. "
            "வேறு எதிலும் உதவவா?"
        )
    return (
        f"Your reservation has been moved from {old_date} at {old_time} to {new_date} at {new_time}. "
        "Is there anything else I can help you with?"
    )


def get_reschedule_not_found_prompt(language: str) -> str:
    """Localized prompt when reschedule details are incomplete."""
    if language == "ta":
        return "மாற்ற வேண்டிய பழைய முன்பதிவு விவரங்களும் புதிய நேரமும் வேண்டும். பழைய தேதி, நேரம், புதிய தேதி, புதிய நேரம் சொல்ல முடியுமா?"
    return (
        "I need the current booking details and the new preferred slot to reschedule. "
        "Could you tell me the old date and time, and the new date and time?"
    )


def get_availability_prompt(language: str, date: str, time: str, is_available: bool, alternative: str | None = None) -> str:
    """Localized availability response."""
    if language == "ta":
        if is_available:
            return f"{date} அன்று {time} மணிநேரம் தற்போது கிடைக்கிறது. முன்பதிவு செய்ய பெயரும் எத்தனை பேர் என்பதையும் சொல்லுங்கள்."
        if alternative:
            return f"{date} அன்று {time} நேரம் கிடைக்கவில்லை. அருகில் கிடைக்கும் நேரம் {alternative}. அதை பதிவு செய்யவா?"
        return f"{date} அன்று {time} நேரம் கிடைக்கவில்லை. வேறு நேரம் முயற்சி செய்யலாமா?"
    if is_available:
        return f"{date} at {time} is currently available. If you would like to book it, may I have your name and party size?"
    if alternative:
        return f"{date} at {time} is not available. The nearest available slot is {alternative}. Would you like me to reserve that instead?"
    return f"{date} at {time} is not available. Would you like to try another time?"
