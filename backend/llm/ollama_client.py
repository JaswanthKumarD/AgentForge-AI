
import os
import requests

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def chat_with_ollama(
    prompt,
    system=None,
    num_predict=1200,
    temperature=0.2,
    **kwargs
):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing in Render Environment")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{MODEL_NAME}:generateContent"
    )

    contents = []

    if isinstance(prompt, list):
        for msg in prompt:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                system = content
                continue

            gemini_role = "model" if role in ("assistant", "model") else "user"

            contents.append({
                "role": gemini_role,
                "parts": [{"text": str(content)}]
            })
    else:
        contents.append({
            "role": "user",
            "parts": [{"text": str(prompt)}]
        })

    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": num_predict
        }
    }

    if system:
        payload["systemInstruction"] = {
            "parts": [{"text": str(system)}]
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
            f"Gemini API error {response.status_code}: {response.text[:500]}"
        )

    data = response.json()
    candidates = data.get("candidates", [])

    if not candidates:
        raise RuntimeError(f"Gemini returned no response: {data}")

    parts = candidates[0].get("content", {}).get("parts", [])
    answer = "".join(
        part.get("text", "")
        for part in parts
        if "text" in part
    )

    if not answer.strip():
        raise RuntimeError("Gemini returned empty response")

    return answer.strip()
