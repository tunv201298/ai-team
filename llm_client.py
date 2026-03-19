"""
llm_client.py — Unified LLM API Wrapper
========================================
Supports switching seamlessly between different AI models and providers
(Anthropic, Gemini, OpenAI) based on the model name and environment setup.
"""

import os
import asyncio
from typing import Optional

# Import provider SDKs
try:
    import anthropic
except ImportError:
    anthropic = None

try:
    import google.generativeai as genai
except ImportError:
    genai = None

try:
    import openai
except ImportError:
    openai = None

def _get_provider(model: str) -> str:
    """Determine the provider based on the model string."""
    model_lower = model.lower()
    if "claude" in model_lower:
        return "anthropic"
    elif "gemini" in model_lower:
        return "gemini"
    elif "gpt" in model_lower or "o1" in model_lower or "o3" in model_lower:
        return "openai"
    elif "deepseek" in model_lower:
        return "deepseek" # DeepSeek uses OpenAI-compatible API format usually
    
    # Default fallback
    return "anthropic"

async def call_llm(model: str, system_prompt: str, user_prompt: str, temperature: float = 0.4, max_tokens: int = 4096) -> str:
    """
    Unified async function to call the appropriate LLM provider.
    """
    provider = _get_provider(model)
    loop = asyncio.get_event_loop()

    if provider == "anthropic":
        if not anthropic:
            raise ImportError("Anthropic SDK is not installed. Run `pip install anthropic`.")
        
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is missing from .env")
            
        client = anthropic.Anthropic(api_key=api_key)
        def _call_anthropic():
            response = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}]
            )
            return response.content[0].text
        
        return await loop.run_in_executor(None, _call_anthropic)
    
    elif provider == "gemini":
        if not genai:
            raise ImportError("Google GenerativeAI SDK is not installed. Run `pip install google-generativeai`.")
            
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing from .env")
            
        genai.configure(api_key=api_key)
        def _call_gemini():
            m = genai.GenerativeModel(
                model_name=model,
                generation_config=genai.GenerationConfig(
                    max_output_tokens=max_tokens,
                    temperature=temperature,
                ),
                system_instruction=system_prompt,
            )
            return m.generate_content(user_prompt).text
            
        return await loop.run_in_executor(None, _call_gemini)
        
    elif provider == "openai":
        if not openai:
            raise ImportError("OpenAI SDK is not installed. Run `pip install openai`.")
            
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY is missing from .env")
            
        client = openai.OpenAI(api_key=api_key)
        def _call_openai():
            # For OpenAI, system prompt goes into the messages list
            response = client.chat.completions.create(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
            )
            return response.choices[0].message.content
            
        return await loop.run_in_executor(None, _call_openai)

    elif provider == "deepseek":
        if not openai:
            raise ImportError("OpenAI SDK is not installed. Run `pip install openai` for DeepSeek support.")
            
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError("DEEPSEEK_API_KEY is missing from .env")
        
        # Deepseek API is OpenAI compatible
        client = openai.OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
        def _call_deepseek():
            response = client.chat.completions.create(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
            )
            return response.choices[0].message.content
            
        return await loop.run_in_executor(None, _call_deepseek)

    else:
        raise ValueError(f"Unsupported provider logic for model: {model}")
