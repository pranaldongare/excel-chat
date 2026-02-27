"""
LLM Client — ChatOllama wrapper for structured JSON output.
Uses local Ollama model with JSON parsing + repair fallbacks.
"""

import asyncio
import re
import time
from typing import Type, TypeVar

from langchain_core.language_models import LLM
from langchain_core.output_parsers import PydanticOutputParser
from langchain_ollama import ChatOllama
from pydantic import BaseModel, PrivateAttr

from core.config import settings
from core.json_sanitizer import parse_llm_json, sanitize_llm_json

T = TypeVar("T", bound=BaseModel)

MAX_RETRIES = 4


class OllamaLLM(LLM):
    """Custom LLM wrapper using ChatOllama to call a local Ollama model."""

    model: str
    port: int
    _client: ChatOllama = PrivateAttr()

    def __init__(self, model: str, port: int = 11434, **kwargs):
        super().__init__(model=model, port=port, **kwargs)
        self._client = ChatOllama(
            model=model,
            base_url=f"{settings.OLLAMA_BASE_URL}:{port}",
            timeout=1000,
            **kwargs,
        )

    @property
    def _llm_type(self) -> str:
        return "ollama_local_llm"

    def _call(self, prompt: str, stop=None) -> str:
        try:
            response = self._client.invoke(prompt, stop=stop)
            # Strip thinking tags if present
            cleaned = re.sub(r"<think>.*?</think>", "", response.content, flags=re.DOTALL)
            cleaned = re.sub(r"<reasoning>.*?</reasoning>", "", cleaned, flags=re.DOTALL)
            return cleaned.strip()
        except Exception as e:
            raise RuntimeError(f"Failed to call Ollama: {e}") from e


# Cache the LLM instance
_llm_instance = None


def _get_llm() -> OllamaLLM:
    global _llm_instance
    if _llm_instance is None:
        _llm_instance = OllamaLLM(
            model=settings.OLLAMA_MODEL,
            port=settings.OLLAMA_PORT,
        )
    return _llm_instance


def _try_parse(raw_output: str, parser, response_schema):
    """Attempt to parse LLM output with sanitization and repair fallbacks."""
    cleaned = sanitize_llm_json(raw_output)

    try:
        return parser.parse(cleaned)
    except Exception:
        pass

    return parse_llm_json(raw_output, response_schema)


async def invoke_llm(prompt: str, response_schema: Type[T]) -> T:
    """
    Invoke the local Ollama LLM with structured output parsing.
    Retries on parse failures with the same prompt.
    """
    parser = PydanticOutputParser(pydantic_object=response_schema)

    full_prompt = f"""{prompt}

CRITICAL OUTPUT RULES:
1. Output must be valid JSON.
2. Escape newlines as \\n and tabs as \\t within JSON strings.
3. If you generate internal reasoning (e.g. inside <think> tags), you MUST produce the final JSON object AFTER the closing </think> tag.
4. Do not output any text before or after the JSON object.

{parser.get_format_instructions()}
"""

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            llm = _get_llm()
            start = time.time()
            raw_output = await asyncio.to_thread(llm._call, full_prompt)
            elapsed = time.time() - start
            print(f"[LLM] Attempt {attempt}/{MAX_RETRIES} — {elapsed:.2f}s")

            result = _try_parse(raw_output, parser, response_schema)
            return result

        except Exception as e:
            print(f"[LLM] Attempt {attempt}/{MAX_RETRIES} failed: {e}")
            if attempt == MAX_RETRIES:
                raise RuntimeError(f"All {MAX_RETRIES} LLM attempts failed: {e}")
            await asyncio.sleep(1)
