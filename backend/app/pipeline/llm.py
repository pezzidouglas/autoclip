from __future__ import annotations

import json
import re
from typing import Any, Protocol

import httpx

DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.0-flash",
    "qwen": "qwen-plus",
    "siliconflow": "Qwen/Qwen2.5-7B-Instruct",
}

COMPAT_BASES = {
    "openai": "https://api.openai.com/v1",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "siliconflow": "https://api.siliconflow.cn/v1",
}


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    def complete_json(self, system: str, user: str) -> dict: ...


def extract_json_object(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", cleaned, flags=re.S)
    if not match:
        raise LLMError("Model did not return JSON")
    parsed = json.loads(match.group(0))
    if not isinstance(parsed, dict):
        raise LLMError("JSON payload was not an object")
    return parsed


class OpenAICompatibleClient:
    def __init__(self, api_key: str, model: str, base_url: str, timeout: float = 45.0) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def complete_json(self, system: str, user: str) -> dict:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.model,
            "temperature": 0.3,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            response = httpx.post(url, headers=headers, json=body, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc
        if response.status_code >= 400:
            # Some compatible gateways reject response_format; retry once without it.
            body.pop("response_format", None)
            response = httpx.post(url, headers=headers, json=body, timeout=self.timeout)
        if response.status_code >= 400:
            raise LLMError(f"LLM HTTP {response.status_code}: {response.text[:240]}")
        data = response.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Unexpected LLM response shape") from exc
        return extract_json_object(content)


class GeminiClient:
    def __init__(self, api_key: str, model: str, timeout: float = 45.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def complete_json(self, system: str, user: str) -> dict:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0.3,
                "responseMimeType": "application/json",
            },
        }
        try:
            response = httpx.post(url, json=body, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise LLMError(f"Gemini request failed: {exc}") from exc
        if response.status_code >= 400:
            raise LLMError(f"Gemini HTTP {response.status_code}: {response.text[:240]}")
        data = response.json()
        try:
            content = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Unexpected Gemini response shape") from exc
        return extract_json_object(content)


class HeuristicClient:
    """Used in tests and when no vendor is configured."""

    def __init__(self, payload: dict | None = None) -> None:
        self.payload = payload or {"clips": []}

    def complete_json(self, system: str, user: str) -> dict:
        return json.loads(json.dumps(self.payload))


def build_client(
    provider: str,
    api_key: str,
    model: str | None = None,
    base_url: str | None = None,
) -> LLMClient | None:
    name = (provider or "none").strip().lower()
    if name in {"", "none", "heuristic", "off"}:
        return None
    if not api_key:
        raise LLMError(f"{name} is selected but no API key is stored")
    chosen_model = (model or "").strip() or DEFAULT_MODELS.get(name, "gpt-4o-mini")
    if name == "gemini":
        return GeminiClient(api_key=api_key, model=chosen_model)
    if name not in COMPAT_BASES and not base_url:
        raise LLMError(f"Unknown LLM provider: {name}")
    return OpenAICompatibleClient(
        api_key=api_key,
        model=chosen_model,
        base_url=(base_url or COMPAT_BASES[name]).rstrip("/"),
    )


SCORE_SYSTEM = (
    "You pick short-form highlight windows from a video transcript. "
    "Return JSON only: {\"clips\":[{\"start\":number,\"end\":number,\"title\":string,"
    "\"score\":number,\"hook\":string,\"reasons\":[string]}]}. "
    "Scores are 0-100. Clips must be self-contained, 12-58 seconds, non-overlapping, "
    "and start on a hook. Titles are punchy, under 80 characters, no hashtags."
)


def score_with_llm(
    client: LLMClient,
    windows: list[Any],
    max_clips: int,
) -> dict:
    preview = []
    for window in windows[:40]:
        preview.append(
            {
                "start": round(window.start, 2),
                "end": round(window.end, 2),
                "score": window.score,
                "text": window.text[:400],
            }
        )
    user = (
        f"Choose up to {max_clips} viral clips from these candidate windows.\n"
        f"{json.dumps(preview, ensure_ascii=False)}"
    )
    return client.complete_json(SCORE_SYSTEM, user)
