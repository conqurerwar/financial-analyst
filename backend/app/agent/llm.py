import json
import re
from typing import Any, Optional
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from app.config import get_settings


def get_llm(
    provider_override: Optional[str] = None,
    api_key_override: Optional[str] = None,
    model_override: Optional[str] = None,
) -> tuple[Optional[BaseChatModel], str]:
    """Instantiate configured LLM (Groq Cloud, Gemini, or OpenAI). Returns (llm, label)."""
    settings = get_settings()
    provider = (provider_override or settings.llm_provider or "groq").strip().lower()

    if provider == "groq":
        api_key = (api_key_override or settings.groq_api_key).strip()
        model = (model_override or settings.groq_model or "llama-3.3-70b-versatile").strip()
        if not api_key or api_key == "your_groq_api_key_here":
            return None, "deterministic-fallback (no Groq API key)"
        llm = ChatOpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
            model=model,
            temperature=0.2,
            max_tokens=4096,
        )
        return llm, f"groq/{model}"

    if provider == "gemini":
        api_key = (api_key_override or settings.gemini_api_key).strip()
        model = (model_override or settings.gemini_model or "gemini-2.5-flash").strip()
        if not api_key or api_key == "your_gemini_api_key_here":
            return None, "deterministic-fallback (no Gemini API key)"
        llm = ChatGoogleGenerativeAI(
            google_api_key=api_key,
            model=model,
            temperature=0.2,
        )
        return llm, f"gemini/{model}"

    if provider == "openai":
        api_key = (api_key_override or settings.openai_api_key).strip()
        model = (model_override or settings.openai_model or "gpt-4o-mini").strip()
        if not api_key:
            return None, "deterministic-fallback (no OpenAI API key)"
        llm = ChatOpenAI(
            api_key=api_key,
            model=model,
            temperature=0.2,
        )
        return llm, f"openai/{model}"

    return None, f"deterministic-fallback (unsupported provider: {provider})"


def _extract_json_block(text: str) -> Any:
    """Extract JSON object/array from raw LLM output, stripping reasoning tags and markdown fences."""
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        brace_start = cleaned.find("{")
        brace_end = cleaned.rfind("}")
        if brace_start != -1 and brace_end > brace_start:
            return json.loads(cleaned[brace_start : brace_end + 1])
        raise


async def invoke_json_llm(
    llm: BaseChatModel,
    system_prompt: str,
    user_prompt: str,
    fallback: Any,
) -> Any:
    """Invoke LLM expecting JSON output, returning fallback on failure."""
    try:
        response = await llm.ainvoke(
            [
                SystemMessage(content=system_prompt + "\nRespond ONLY with valid JSON."),
                HumanMessage(content=user_prompt),
            ]
        )
        content = response.content if isinstance(response.content, str) else str(response.content)
        return _extract_json_block(content)
    except Exception:
        return fallback


async def invoke_text_llm(
    llm: BaseChatModel,
    system_prompt: str,
    user_prompt: str,
    fallback: str,
) -> str:
    """Invoke LLM expecting Markdown prose, returning fallback on failure."""
    try:
        response = await llm.ainvoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )
        content = response.content if isinstance(response.content, str) else str(response.content)
        return content.strip() or fallback
    except Exception:
        return fallback
