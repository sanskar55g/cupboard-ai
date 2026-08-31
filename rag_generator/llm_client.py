"""
LLM Client for DataChat.
Handles Groq API integration, key pool rotation (FR-KEY-1..11), and markdown generation.
"""

import os
import re
import time
from typing import List, Optional, Dict, Any
from .env_manager import get_env
from .key_pool import LLMKeyPool, KeyPoolRateLimitError, ManagedKey


class GroqLLMClient:
    """Client for Groq LLM API with key pooling, automatic failover, and rate-limit cooldown."""

    DEFAULT_MODEL = "llama-3.3-70b-versatile"
    FALLBACK_MODEL = "llama-3.1-8b-instant"

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.model = model or get_env("GROQ_SQL_MODEL", self.DEFAULT_MODEL)
        self.key_pool = LLMKeyPool(keys=[api_key] if api_key else None)

    def generate(self, system_prompt: str, user_prompt: str, temperature: float = 0.1, max_tokens: int = 8192) -> str:
        """
        Generate text completion with automatic key rotation and failover on rate limits.
        """
        import groq

        max_attempts = max(3, len(self.key_pool.keys) * 2)
        last_error = None

        for attempt in range(max_attempts):
            try:
                active_key_obj: ManagedKey = self.key_pool.acquire_key()
            except KeyPoolRateLimitError as rle:
                # All keys are cooling, raise immediately so API can return 429
                raise rle
            except Exception as e:
                raise e

            try:
                client = groq.Groq(api_key=active_key_obj.secret_key)
                response = client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=temperature,
                    max_tokens=max_tokens
                )
                output = response.choices[0].message.content
                return self._clean_markdown_output(output)

            except Exception as e:
                last_error = e
                # Record error in pool to trigger cooldown or retirement
                self.key_pool.handle_error(active_key_obj, e)

                # If nearing last retry, attempt fallback model
                if attempt == max_attempts - 2:
                    self.model = self.FALLBACK_MODEL

                time.sleep(0.5)

        raise RuntimeError(f"Failed LLM generation after {max_attempts} attempts: {last_error}")

    @staticmethod
    def _clean_markdown_output(text: str) -> str:
        """Strip wrapping code fences if the model wrapped the whole document in ```markdown."""
        cleaned = text.strip()
        if cleaned.startswith("```markdown"):
            cleaned = cleaned[len("```markdown"):].strip()
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:].strip()

        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()

        return cleaned
