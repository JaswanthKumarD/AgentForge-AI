
import os
import requests

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

def ollama_models():
    return [MODEL_NAME]

def chat_with_ollama(prompt, system=None, num_predict=1200):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing in Render Environment")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{MODEL_NAME}:generateContent"
    )

    text = (
        f"System instructions:\n{system}\n\nUser request:\n{prompt}"
        if system
        else str(prompt)
    )

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": text}]
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": num_predict
        }
    }

    response = requests.post(
        url,
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=120
    )

    if not response.ok:
        raise RuntimeError(
            f"Gemini API error {response.status_code}: "
            f"{response.text[:500]}"
        )

    data = response.json()
    candidates = data.get("candidates", [])

    if not candidates:
        raise RuntimeError("Gemini returned no response")

    parts = candidates[0].get("content", {}).get("parts", [])
    answer = "".join(p.get("text", "") for p in parts)

    return answer.strip()
