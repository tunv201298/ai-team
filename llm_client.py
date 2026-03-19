"""
llm_client.py — Unified LLM API with Chained Model Fallback
=============================================================
Hỗ trợ multiple providers: Anthropic, Gemini, OpenAI, DeepSeek.

Thiết lập ACTIVE_MODELS dạng chuỗi phân cách bởi dấu phẩy trong .env:
  ACTIVE_MODEL=claude-3-5-sonnet-20241022,gemini-2.5-pro,gpt-4o

Nếu model đầu tiên hết quota/bị lỗi rate limit → tự động chuyển sang model tiếp theo.
"""

import os
from typing import Optional

# ─────────────────────────────────────────
# OPTIONAL PROVIDER IMPORTS
# ─────────────────────────────────────────
try:
    import anthropic as _anthropic
except ImportError:
    _anthropic = None

try:
    import google.generativeai as _genai
except ImportError:
    _genai = None

try:
    import openai as _openai
except ImportError:
    _openai = None


# ─────────────────────────────────────────
# MODEL CHAIN CONFIG
# ─────────────────────────────────────────
def get_model_chain() -> list[str]:
    """
    Đọc ACTIVE_MODEL từ .env (có thể là chuỗi phân cách bởi dấu phẩy).
    Ví dụ: ACTIVE_MODEL=claude-3-5-sonnet-20241022,gemini-2.5-pro,gpt-4o
    """
    raw = os.getenv("ACTIVE_MODEL", "claude-3-5-sonnet-20241022")
    return [m.strip() for m in raw.split(",") if m.strip()]


def get_provider(model: str) -> str:
    """Xác định provider dựa vào tên model."""
    m = model.lower()
    if "claude" in m:
        return "anthropic"
    elif "gemini" in m:
        return "gemini"
    elif "gpt" in m or "o1" in m or "o3" in m or "o4" in m:
        return "openai"
    elif "deepseek" in m:
        return "deepseek"
    return "anthropic"


# ─────────────────────────────────────────
# RATE LIMIT DETECTION
# ─────────────────────────────────────────
RATE_LIMIT_KEYWORDS = [
    "rate limit", "ratelimit", "quota", "429",
    "too many requests", "exhausted", "overloaded",
    "resource_exhausted", "insufficient_quota",
]

def is_rate_limit_error(e: BaseException) -> bool:
    msg = str(e).lower()
    return any(kw in msg for kw in RATE_LIMIT_KEYWORDS)


# ─────────────────────────────────────────
# SINGLE PROVIDER CALL (sync, runs in executor)
# ─────────────────────────────────────────
def _call_anthropic(model: str, system: str, user: str, temp: float, max_tokens: int) -> str:
    if not _anthropic:
        raise ImportError("anthropic SDK chưa cài. Chạy: pip install anthropic")
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("ANTHROPIC_API_KEY chưa được set trong .env")
    client = _anthropic.Anthropic(api_key=key)
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temp,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return resp.content[0].text


def _call_gemini(model: str, system: str, user: str, temp: float, max_tokens: int) -> str:
    if not _genai:
        raise ImportError("google-generativeai SDK chưa cài. Chạy: pip install google-generativeai")
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise ValueError("GEMINI_API_KEY chưa được set trong .env")
    _genai.configure(api_key=key)
    m = _genai.GenerativeModel(
        model_name=model,
        generation_config=_genai.GenerationConfig(max_output_tokens=max_tokens, temperature=temp),
        system_instruction=system,
    )
    return m.generate_content(user).text


def _call_openai_compat(model: str, system: str, user: str, temp: float, max_tokens: int,
                         base_url: Optional[str] = None, api_key_env: str = "OPENAI_API_KEY") -> str:
    if not _openai:
        raise ImportError("openai SDK chưa cài. Chạy: pip install openai")
    key = os.getenv(api_key_env)
    if not key:
        raise ValueError(f"{api_key_env} chưa được set trong .env")
    kwargs = dict(api_key=key)
    if base_url:
        kwargs["base_url"] = base_url
    client = _openai.OpenAI(**kwargs)
    resp = client.chat.completions.create(
        model=model,
        temperature=temp,
        max_tokens=max_tokens,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return resp.choices[0].message.content


def _call_one(model: str, system: str, user: str, temp: float, max_tokens: int) -> str:
    """Gọi một model cụ thể, raise exception nếu lỗi."""
    provider = get_provider(model)
    if provider == "anthropic":
        return _call_anthropic(model, system, user, temp, max_tokens)
    elif provider == "gemini":
        return _call_gemini(model, system, user, temp, max_tokens)
    elif provider == "openai":
        return _call_openai_compat(model, system, user, temp, max_tokens,
                                    api_key_env="OPENAI_API_KEY")
    elif provider == "deepseek":
        return _call_openai_compat(model, system, user, temp, max_tokens,
                                    base_url="https://api.deepseek.com",
                                    api_key_env="DEEPSEEK_API_KEY")
    else:
        raise ValueError(f"Không xác định được provider cho model: {model}")


# ─────────────────────────────────────────
# PUBLIC ASYNC INTERFACE
# ─────────────────────────────────────────
import asyncio

async def call_llm(
    model_chain: list[str],
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.4,
    max_tokens: int = 4096,
    label: str = "",        # dùng cho log, vd: tên role
) -> tuple[str, str]:
    """
    Thử lần lượt các model trong chain cho đến khi thành công.

    Returns:
        (result_text, model_used)
    """
    loop = asyncio.get_event_loop()
    prefix = f"[{label}] " if label else ""

    last_error: Optional[BaseException] = None
    for model in model_chain:
        provider = get_provider(model)
        try:
            print(f"  {prefix}→ Gọi: {model} ({provider})")
            result = await loop.run_in_executor(
                None,
                lambda m=model: _call_one(m, system_prompt, user_prompt, temperature, max_tokens)
            )
            return result, model

        except BaseException as e:
            if is_rate_limit_error(e):
                print(f"  {prefix}⚠️  {model} hết quota/rate-limit. Chuyển sang model tiếp theo...")
                last_error = e
                continue
            else:
                # Lỗi nghiêm trọng, không fallback
                raise

    raise RuntimeError(
        f"{prefix}Tất cả models trong chain đều thất bại. "
        f"Chain: {model_chain}\nLỗi cuối: {last_error}"
    )
