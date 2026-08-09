import json
import time
from typing import Any

import httpx

from app.config import settings


def _ollama_format_field(schema: dict[str, Any]) -> Any:
    if settings.ollama_json_schema_format:
        return schema
    return "json"


class OllamaError(RuntimeError):
    pass


class OllamaTimeoutError(OllamaError):
    pass


def ollama_generate_json(
    *,
    system: str,
    user: str,
    schema: dict[str, Any],
    timeout_s: float = 120.0,
    options: dict[str, Any] | None = None,
    retries: int = 1,
) -> dict:
    import threading

    base_user = user
    last_err: str | None = None

    for attempt in range(retries + 1):
        attempt_user = base_user
        if attempt > 0 and last_err:
            attempt_user = (
                "ВНИМАНИЕ: предыдущий ответ был невалидным. "
                "Верни ТОЛЬКО валидный JSON по схеме, без префиксов и пояснений.\n\n"
                + base_user
            )

        payload = {
            "model": settings.ollama_model,
            "keep_alive": settings.ollama_keep_alive,
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": attempt_user},
            ],
            "format": _ollama_format_field(schema),
            "options": options or {},
        }

        url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"

        timed_out = threading.Event()
        _resp_holder: list[httpx.Response | Exception] = []

        def _do_request() -> None:
            try:
                with httpx.Client(timeout=httpx.Timeout(connect=5.0, read=timeout_s, write=10.0, pool=5.0)) as client:
                    _resp_holder.append(client.post(url, json=payload))
            except Exception as exc:
                _resp_holder.append(exc)

        t = threading.Thread(target=_do_request, daemon=True)
        deadline = threading.Timer(timeout_s, timed_out.set)
        deadline.start()
        t.start()
        t.join(timeout=timeout_s + 2)
        deadline.cancel()

        if timed_out.is_set() or not _resp_holder:
            raise OllamaTimeoutError(
                f"Ollama не ответил за {timeout_s:.0f} с (попытка {attempt + 1})"
            )

        result = _resp_holder[0]
        if isinstance(result, httpx.ConnectError):
            raise OllamaError(
                f"Не удалось подключиться к Ollama ({settings.ollama_base_url}): {result}. "
                "На хосте запустите Ollama (приложение или `ollama serve`)."
            )
        if isinstance(result, Exception):
            last_err = str(result)
            continue

        resp: httpx.Response = result
        if resp.status_code >= 400:
            raise OllamaError(f"Ollama HTTP {resp.status_code}: {resp.text[:500]}")

        data = resp.json()
        content = (((data or {}).get("message") or {}).get("content")) or ""

        if not content.strip():
            last_err = "empty content"
            continue

        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            last_err = f"JSONDecodeError: {e}"
            continue

    raise OllamaError(f"Invalid JSON from model after {retries + 1} attempts: {last_err}")
