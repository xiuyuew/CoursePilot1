import os
import time
import requests

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")


def generate_with_ollama(prompt, model=None, temperature=0.2):
    model_name = model or OLLAMA_MODEL
    started = time.perf_counter()

    print(f"[PERF] OLLAMA START | model={model_name} | prompt_chars={len(prompt)}", flush=True)

    url = f"{OLLAMA_BASE_URL}/api/chat"
    payload = {
        "model": model_name,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "stream": False,
        "options": {
            "temperature": temperature
        }
    }

    try:
        response = requests.post(url, json=payload, timeout=600)
        response.raise_for_status()
        data = response.json()

        message = data.get("message", {})
        content = str(message.get("content", "")).strip()

        took = time.perf_counter() - started
        print(f"[PERF] OLLAMA END   | model={model_name} | took={took:.2f}s | output_chars={len(content)}", flush=True)

        return content

    except Exception as e:
        took = time.perf_counter() - started
        print(f"[PERF] OLLAMA FAIL  | model={model_name} | took={took:.2f}s | error={repr(e)}", flush=True)
        raise RuntimeError(f"Ollama generation failed: {e}")