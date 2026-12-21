"""Free Gemini OCR utility using the PROCESS GEMINI_API_KEY env variable."""

import os
import json
import base64
import urllib.request
import logging

logger = logging.getLogger(__name__)

def run_gemini_ocr(image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    """Run OCR on image bytes using Google Gemini API."""
    if os.getenv("EDUAI_OCR_ENABLED") != "1":
        return ""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        logger.warning("GEMINI_API_KEY not found. Skipping OCR.")
        return ""
    
    # Standardize mime types (Gemini API expects image/jpeg, image/png, image/webp, image/heic, image/heif)
    if not mime_type or "/" not in mime_type:
        mime_type = "image/jpeg"
    else:
        lower_mime = mime_type.lower()
        if "png" in lower_mime:
            mime_type = "image/png"
        elif "webp" in lower_mime:
            mime_type = "image/webp"
        else:
            mime_type = "image/jpeg"
        
    base64_data = base64.b64encode(image_bytes).decode("utf-8")
    
    # Using gemini-3.5-flash as it is the standard working model in the application
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": "Tu es un assistant spécialisé dans la transcription de documents pédagogiques (cours, exercices, etc.). Extrais fidèlement et intégralement tout le texte présent dans cette image en français (formules mathématiques en format texte, questions, corrigés, etc.). Ne fais aucun commentaire personnel ou d'introduction/conclusion, donne uniquement le texte extrait brut."
                    },
                    {
                        "inlineData": {
                            "mimeType": mime_type,
                            "data": base64_data
                        }
                    }
                ]
            }
        ]
    }
    
    import time
    import urllib.error
    
    max_retries = 3
    delay = 2.0
    
    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                candidates = res_data.get("candidates", [])
                if candidates:
                    content = candidates[0].get("content", {})
                    parts = content.get("parts", [])
                    if parts:
                        text = parts[0].get("text", "")
                        return text.strip()
                return ""
        except urllib.error.HTTPError as err:
            if err.code == 429 and attempt < max_retries - 1:
                logger.warning(f"Gemini API rate limit hit (429). Retrying in {delay}s...")
                time.sleep(delay)
                delay *= 2.0
            else:
                logger.error(f"Gemini OCR API request failed (HTTP {err.code}): {err}")
                return ""
        except Exception as exc:
            logger.error(f"Gemini OCR API request failed: {exc}")
            return ""
    return ""
