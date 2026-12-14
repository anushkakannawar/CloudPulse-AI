"""Optional OpenAI-compatible or Ollama prose generation with an offline evidence summary."""

import os
import httpx


async def narrate(instruction, evidence, fallback):
    key = os.getenv("OPENAI_API_KEY")
    ollama = os.getenv("OLLAMA_BASE_URL")
    if not (key or ollama):
        return fallback, "template"
    messages = [
        {"role": "system", "content": instruction},
        {"role": "user", "content": evidence},
    ]
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            if key:
                res = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": "Bearer " + key},
                    json={
                        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                        "messages": messages,
                        "temperature": 0,
                    },
                )
                res.raise_for_status()
                content = res.json()["choices"][0]["message"]["content"]
                provider = "openai"
            else:
                res = await client.post(
                    ollama.rstrip("/") + "/api/chat",
                    json={
                        "model": os.getenv("OLLAMA_MODEL", "qwen2.5:0.5b"),
                        "stream": False,
                        "messages": messages,
                        "options": {
                            "temperature": 0,
                            "num_predict": 160,
                            "num_ctx": 2048,
                            "num_batch": 32,
                            "num_thread": 2,
                        },
                    },
                )
                res.raise_for_status()
                content = res.json()["message"]["content"]
                provider = "ollama"
            if isinstance(content, str) and content.strip():
                return content.strip(), provider
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        pass
    return fallback, "template"
