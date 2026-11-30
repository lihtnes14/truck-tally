import io
from dataclasses import dataclass

import speech_recognition as sr

from ..config import DEFAULT_LANGUAGE


@dataclass
class TranscriptResult:
    text: str
    language: str
    provider: str = "google-stt"
    alternatives: list[str] | None = None


def transcribe_wav_bytes(wav_bytes: bytes, language: str = DEFAULT_LANGUAGE) -> TranscriptResult:
    """Transcribe in-memory WAV bytes via Google STT without saving any audio file."""
    if not wav_bytes:
        raise ValueError("Empty audio payload.")

    recognizer = sr.Recognizer()
    with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
        audio_data = recognizer.record(source)

    try:
        raw = recognizer.recognize_google(audio_data, language=language, show_all=True)
    except sr.UnknownValueError:
        raw = {}
    except sr.RequestError as exc:
        raise RuntimeError(f"Google STT request failed: {exc}") from exc

    alts = [
        alt["transcript"].strip()
        for alt in (raw.get("alternative", []) if isinstance(raw, dict) else [])
        if alt.get("transcript")
    ]
    primary = alts[0] if alts else ""
    return TranscriptResult(text=primary, language=language, alternatives=alts[:4])
