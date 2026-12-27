
import os
import time
import requests


def call_llm(payload):
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not groq_key and not gemini_key:
        raise RuntimeError("Missing GROQ_API_KEY and GEMINI_API_KEY")

    if groq_key:
        url = "https://api.groq.com/openai/v1/chat/completions"
        model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        headers = {
            "Authorization": f"Bearer {groq_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a rigorous global investment intelligence "
                        "analyst. Return valid JSON only, following the "
                        "requested report structure. Be evidence-led and "
                        "never invent facts."
                    ),
                },
                {
                    "role": "user",
                    "content": str(payload),
                },
            ],
            "temperature": 0.2,
            "max_tokens": 7000,
            "response_format": {"type": "json_object"},
        }
    else:
        # Keep your existing Gemini implementation if you use Gemini.
        raise RuntimeError(
            "Gemini fallback is not configured in this version. "
            "Configure GROQ_API_KEY or restore your Gemini implementation."
        )

    for attempt in range(5):
        try:
            response = requests.post(
                url,
                headers=headers,
                json=body,
                timeout=120,
            )

            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                try:
                    wait_seconds = float(retry_after)
                except (TypeError, ValueError):
                    wait_seconds = min(30 * (2 ** attempt), 300)

                print(
                    f"Groq rate limit (429). "
                    f"Waiting {wait_seconds:.0f}s "
                    f"before retry {attempt + 1}/5."
                )
                if attempt == 4:
                    response.raise_for_status()
                time.sleep(wait_seconds)
                continue

            if response.status_code in (500, 502, 503, 504):
                wait_seconds = min(10 * (2 ** attempt), 120)
                print(
                    f"Groq server error {response.status_code}. "
                    f"Retrying in {wait_seconds}s."
                )
                response.raise_for_status()

            response.raise_for_status()

            raw = response.json()["choices"][0]["message"]["content"]
            import json
            return json.loads(raw)

        except requests.exceptions.HTTPError:
            if attempt == 4:
                raise
            if response.status_code != 429:
                raise

        except (requests.exceptions.Timeout,
                requests.exceptions.ConnectionError):
            if attempt == 4:
                raise
            wait_seconds = min(10 * (2 ** attempt), 120)
            print(f"Connection issue. Retrying in {wait_seconds}s.")
            time.sleep(wait_seconds)

    raise RuntimeError("Groq request failed after all retries.")
