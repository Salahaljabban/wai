import os
from typing import Any, Dict

import httpx


LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama").lower()
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://ollama:11434")

# OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

# OpenRouter
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/auto")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
OPENROUTER_SITE_URL = os.getenv("OPENROUTER_SITE_URL", "")
OPENROUTER_APP_NAME = os.getenv("OPENROUTER_APP_NAME", "AI Analyst")


SYSTEM_PROMPT = (
    "You are a Wazuh SOC analyst. Summarize the alert, assess severity, "
    "and propose exactly one safe, reversible action. Respond strictly as JSON with keys: "
    "summary, severity (low|medium|high|critical), proposed_action: {name, reason, parameters}."
)


async def analyze_with_llm(alert: Dict[str, Any], playbooks: Dict[str, Any]) -> Dict[str, Any]:
    # Minimal heuristic fallback if LLM unavailable
    try:
        if LLM_PROVIDER == "ollama":
            return await _analyze_with_ollama(alert, playbooks)
        elif LLM_PROVIDER == "openai":
            return await _analyze_with_openai(alert, playbooks)
        elif LLM_PROVIDER == "openrouter":
            return await _analyze_with_openrouter(alert, playbooks)
        elif LLM_PROVIDER == "azure":
            return await _analyze_with_azure(alert, playbooks)
        else:
            return _fallback_analysis(alert)
    except Exception:
        return _fallback_analysis(alert)


def _fallback_analysis(alert: Dict[str, Any]) -> Dict[str, Any]:
    rule_desc = (
        alert.get("rule", {}).get("description")
        or alert.get("rule", {}).get("id", "")
    )
    src_ip = (
        alert.get("data", {}).get("srcip")
        or alert.get("agent", {}).get("ip")
        or alert.get("source", {}).get("ip")
    )

    if src_ip and "ssh" in str(rule_desc).lower():
        return {
            "summary": f"Potential SSH brute-force from {src_ip}",
            "severity": "medium",
            "proposed_action": {
                "name": "block_ip",
                "reason": "Reduce brute-force attempts",
                "parameters": {"ip": src_ip},
            },
        }
    return {
        "summary": rule_desc or "Wazuh alert",
        "severity": "low",
        "proposed_action": {"name": "noop", "reason": "No immediate remediation", "parameters": {}},
    }


def _build_user_prompt(alert: Dict[str, Any], playbooks: Dict[str, Any]) -> str:
    play = "\n\n".join(
        f"Playbook: {k}\n{v}" for k, v in (playbooks or {}).items()
    )
    return (
        "Analyze this Wazuh alert and reply with JSON only.\n\n"
        f"Alert JSON:\n{alert}\n\n"
        f"Context:\n{play}\n\n"
        "JSON schema: {\n"
        "  \"summary\": string,\n"
        "  \"severity\": one of [low, medium, high, critical],\n"
        "  \"proposed_action\": {\n"
        "     \"name\": string,\n"
        "     \"reason\": string,\n"
        "     \"parameters\": object\n"
        "  }\n"
        "}\n"
    )


async def _analyze_with_ollama(alert: Dict[str, Any], playbooks: Dict[str, Any]) -> Dict[str, Any]:
    url = f"{OLLAMA_HOST}/api/chat"
    payload = {
        "model": "llama3.1:8b-instruct",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(alert, playbooks)},
        ],
        "stream": False,
        "options": {"temperature": 0.1},
    }
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        data = r.json()
        content = data.get("message", {}).get("content", "{}")
        try:
            return json_safe(content)
        except Exception:
            return _fallback_analysis(alert)


async def _analyze_with_openai(alert: Dict[str, Any], playbooks: Dict[str, Any]) -> Dict[str, Any]:
    if not OPENAI_API_KEY:
        return _fallback_analysis(alert)
    url = f"{OPENAI_BASE_URL}/chat/completions"
    payload = {
        "model": OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(alert, playbooks)},
        ],
        "temperature": 0.1,
        # Attempt JSON mode when supported
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(url, headers=headers, json={k: v for k, v in payload.items() if v is not None})
        # If JSON mode not supported, retry without response_format
        if r.status_code >= 400 and "response_format" in payload:
            payload.pop("response_format", None)
            r = await client.post(url, headers=headers, json=payload)
        r.raise_for_status()
        data = r.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "{}")
        try:
            return json_safe(content)
        except Exception:
            return _fallback_analysis(alert)


async def _analyze_with_azure(alert: Dict[str, Any], playbooks: Dict[str, Any]) -> Dict[str, Any]:
    return _fallback_analysis(alert)


async def _analyze_with_openrouter(alert: Dict[str, Any], playbooks: Dict[str, Any]) -> Dict[str, Any]:
    if not OPENROUTER_API_KEY:
        return _fallback_analysis(alert)
    url = f"{OPENROUTER_BASE_URL}/chat/completions"
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(alert, playbooks)},
        ],
        "temperature": 0.1,
        # Some models may not support json mode; handled similarly to OpenAI
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    if OPENROUTER_SITE_URL:
        headers["HTTP-Referer"] = OPENROUTER_SITE_URL
    if OPENROUTER_APP_NAME:
        headers["X-Title"] = OPENROUTER_APP_NAME
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(url, headers=headers, json={k: v for k, v in payload.items() if v is not None})
        if r.status_code >= 400 and "response_format" in payload:
            payload.pop("response_format", None)
            r = await client.post(url, headers=headers, json=payload)
        r.raise_for_status()
        data = r.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "{}")
        try:
            return json_safe(content)
        except Exception:
            return _fallback_analysis(alert)


def json_safe(s: str) -> Dict[str, Any]:
    s = s.strip()
    # Extract JSON block if model returned markdown code fences
    if s.startswith("```"):
        s = s.strip("`\n").split("\n", 1)[-1]
    import json as _json
    return _json.loads(s)
