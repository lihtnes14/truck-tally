import json
from datetime import date, datetime

from openai import OpenAI

from ..config import IS_AZURE, LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
from ..schemas import TripExtraction


def _normalize_date_dmy(raw_date: str | None) -> str | None:
    if not raw_date or not raw_date.strip():
        return None
    val = raw_date.strip()
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(val, fmt).strftime("%d-%m-%Y")
        except ValueError:
            continue
    return val


def extract_trip_fields(transcript: str, alternatives: list[str] | None = None) -> dict:
    """Extract dc_number, stops/route, price, and dd-mm-YYYY date in English."""
    if not transcript.strip():
        return {"dc_number": None, "stops": [], "route": None, "price": None, "date": None}
    if not LLM_API_KEY:
        raise RuntimeError("AZURE_OPENAI_API_KEY (or OPENAI_API_KEY) is not set in .env.")

    client_kwargs: dict = {"api_key": LLM_API_KEY, "base_url": LLM_BASE_URL}
    if IS_AZURE:
        client_kwargs["default_headers"] = {"api-key": LLM_API_KEY}
    client = OpenAI(**client_kwargs)

    today_str = date.today().strftime("%d-%m-%Y")
    system_prompt = (
        "You extract transportation trip billing details from Tamil, English, or Tamil-English transcripts.\n"
        f"Today's date is {today_str}.\n"
        "Return ONLY a JSON object with exact keys: dc_number, stops, price, date.\n"
        "Rules:\n"
        "- dc_number: Delivery Challan (DC) number if mentioned (e.g., 'DC number 452' -> '452', 'DC-104' -> 'DC-104'), in English/ASCII, or null.\n"
        "- stops: ordered JSON array of English location names from origin through any intermediate checkpoints to final destination (e.g., ['Unit A', 'Guindy', 'Tambaram', 'Unit B']). Return [] if no locations are mentioned.\n"
        "- ALL output text (dc_number, stops) MUST be in English (ASCII/Latin script). Transliterate or translate Tamil names/places into clean English (e.g., 'யூனிட் பி' -> 'Unit B', 'சென்னை' -> 'Chennai'). Never output Tamil script.\n"
        "- Check any STT alternatives provided to resolve phonetic Tamil STT slips on English words/letters.\n"
        "- price must be a number (no currency symbol) or null.\n"
        "- date must be DD-MM-YYYY (resolve relative words like today/yesterday/இன்று/நேற்று using today's date) or null.\n"
        "- If any field is missing or ambiguous, return null (or [] for stops). Do NOT guess."
    )

    user_content = f"Primary transcript: {transcript}"
    if alternatives and len(alternatives) > 1:
        user_content += "\nSTT alternatives:\n" + "\n".join(f"- {a}" for a in alternatives[1:])

    response = client.chat.completions.create(
        model=LLM_MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    )
    raw_json = json.loads(response.choices[0].message.content or "{}")
    validated = TripExtraction.model_validate(raw_json).model_dump(by_alias=True)
    stops = [s.strip() for s in validated.get("stops", []) if s and s.strip()]
    validated["stops"] = stops
    validated["route"] = " → ".join(stops) if stops else None
    validated["date"] = _normalize_date_dmy(validated.get("date"))
    return validated
