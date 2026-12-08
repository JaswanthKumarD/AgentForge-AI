"""Local Ollama HTTP client used by AgentForge AI."""
import json
import urllib.request
import urllib.error
import socket

OLLAMA_BASE_URL = "http://127.0.0.1:11434"
MODEL_NAME = "qwen3:4b-instruct"


def ollama_models():
    request = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8")).get("models", [])


def chat_with_ollama(prompt: str, system: str = None, num_predict: int = 1024) -> str:
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
        "think": False,
        "keep_alive": "10m",
        "options": {
            "temperature": 0.2,
            "num_predict": num_predict,
            "repeat_penalty": 1.05
        }
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{OLLAMA_BASE_URL}/api/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            result = json.loads(response.read().decode("utf-8"))
        content = result.get("message", {}).get("content", "")
        if not content.strip():
            raise RuntimeError("Ollama returned an empty response.")
        return content
    except socket.timeout as exc:
        raise RuntimeError("Ollama timed out after 15 minutes. Try a smaller project request.") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Cannot connect to Ollama at {OLLAMA_BASE_URL}: {exc}") from exc
