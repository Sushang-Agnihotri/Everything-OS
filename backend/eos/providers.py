"""AI providers: one OpenAI-compatible adapter plus Anthropic."""
import json
import re

import httpx

from . import core

# name: (label, base url, needs key, billing note)
PRESETS = {
    "ollama": ("Ollama (local)", "http://127.0.0.1:11434/v1", False, "Free - runs on your computer"),
    "lmstudio": ("LM Studio / llama.cpp (local)", "http://127.0.0.1:1234/v1", False, "Free - runs on your computer"),
    "openai": ("OpenAI", "https://api.openai.com/v1", True, "Paid API"),
    "anthropic": ("Anthropic", "https://api.anthropic.com/v1", True, "Paid API"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", True, "Free tier with limits, then paid"),
    "groq": ("Groq", "https://api.groq.com/openai/v1", True, "Free tier with limits, then paid"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", True, "Paid; some models free with limits"),
    "custom": ("Custom (OpenAI-compatible)", "", False, "Depends on the server"),
}


class ProviderError(RuntimeError):
    pass


def configured():
    """[{id, model, base, ...}] in the order they should be tried."""
    cfg = core.get("providers", {})
    order = sorted(cfg, key=lambda k: (not cfg[k].get("preferred"), k))
    return [dict(cfg[k], id=k) for k in order if k in PRESETS and cfg[k].get("model")]


def describe():
    cfg = core.get("providers", {})
    return [
        {
            "id": k, "label": v[0], "base": cfg.get(k, {}).get("base") or v[1], "needs_key": v[2], "billing": v[3],
            "model": cfg.get(k, {}).get("model", ""), "preferred": cfg.get(k, {}).get("preferred", False),
            "has_key": core.has_secret("ai:" + k),
        }
        for k, v in PRESETS.items()
    ]


def _headers(pid):
    key = core.get_secret("ai:" + pid)
    if PRESETS[pid][2] and not key:
        raise ProviderError(f"{PRESETS[pid][0]} needs an API key")
    if pid == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return {"Authorization": f"Bearer {key}"} if key else {}


def _base(p):
    return (p.get("base") or PRESETS[p["id"]][1]).rstrip("/")


def models(pid):
    p = dict(core.get("providers", {}).get(pid, {}), id=pid)
    r = httpx.get(_base(p) + "/models", headers=_headers(pid), timeout=15)
    r.raise_for_status()
    return sorted(m["id"] for m in r.json().get("data", []))


def _call(p, system, user, max_tokens, json_mode=False):
    pid = p["id"]
    if pid == "anthropic":
        body = {"model": p["model"], "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": user}]}
        r = httpx.post(_base(p) + "/messages", json=body, headers=_headers(pid), timeout=300)
    else:
        body = {"model": p["model"], "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        body["max_completion_tokens" if pid == "openai" else "max_tokens"] = max_tokens
        if json_mode and pid in ("ollama", "openai", "groq"):
            body["response_format"] = {"type": "json_object"}
        if json_mode and pid != "openai":  # some OpenAI models reject a temperature
            body["temperature"] = 0  # the same request should give the same plan
        r = httpx.post(_base(p) + "/chat/completions", json=body, headers=_headers(pid), timeout=300)
    if r.status_code >= 400:
        raise ProviderError(f"{r.status_code}: {r.text[:300]}")
    d = r.json()
    if pid == "anthropic":
        text = "".join(b.get("text", "") for b in d.get("content", []))
        usage = d.get("usage", {})
        tokens = (usage.get("input_tokens", 0), usage.get("output_tokens", 0))
    else:
        text = d["choices"][0]["message"].get("content") or ""
        usage = d.get("usage") or {}
        tokens = (usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
    total = core.get("usage", {})
    row = total.setdefault(f"{pid}/{p['model']}", [0, 0, 0])
    row[0] += 1
    row[1] += tokens[0]
    row[2] += tokens[1]
    core.put("usage", total)
    return text


def chat(system: str, user: str, max_tokens: int = 4000, json_mode: bool = False) -> str:
    """Try each configured provider in turn; fail loudly if none works."""
    errors = []
    for p in configured():
        try:
            return _call(p, system, user, max_tokens, json_mode)
        except (httpx.HTTPError, ProviderError, KeyError, ValueError) as e:
            errors.append(f"{p['id']}: {e}")
            core.audit("provider_failed", errors[-1])
    if not errors:
        raise ProviderError("No AI model is set up yet. Open Settings > AI providers.")
    raise ProviderError("All AI providers failed. " + " | ".join(errors))


def chat_json(system: str, user: str, object_only: bool = False):
    text = chat(system + "\nReply with one JSON value only, no prose and no code fences.", user, json_mode=object_only)
    match = re.search(r"[\[{].*[\]}]", text, re.S)
    if not match:
        raise ProviderError("The model did not return JSON: " + text[:200])
    return json.loads(match.group(0))
