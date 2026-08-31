"""
LLM API Key Rotation & Rate-Limit Management Pool.
Implements FR-KEY-1 through FR-KEY-11 from the DataChat PRD:
- Multi-key pool configuration (GROQ_API_KEYS / GROQ_API_KEY_n)
- Least-Recently-Used (LRU) rotation across healthy keys
- Per-key RPM (Requests per Minute) and TPM (Tokens per Minute) sliding-window budgets
- Automatic cooldown on HTTP 429 using Retry-After headers/messages
- Quota exhaustion cooldown on 413 / token-limit errors
- Permanent retirement on 401/403 invalid credentials
- Typed RateLimitError carrying earliest retryAfterMs when all keys are cooling
- Opaque masked key IDs in logs (key-1, key-2)
"""

import time
import os
import re
import random
from typing import List, Dict, Any, Optional, Tuple
from .env_manager import get_env


class KeyState:
    ACTIVE = "ACTIVE"
    COOLING_DOWN = "COOLING_DOWN"
    RETIRED = "RETIRED"


class ManagedKey:
    """Represents a single managed LLM API Key with budget and health state."""

    def __init__(self, key_id: str, secret_key: str, rpm_budget: int = 30, tpm_budget: int = 60000):
        self.key_id = key_id
        self.secret_key = secret_key
        self.rpm_budget = rpm_budget
        self.tpm_budget = tpm_budget

        self.state = KeyState.ACTIVE
        self.cooldown_until: float = 0.0
        self.consecutive_failures = 0
        self.total_requests = 0
        self.total_tokens = 0
        self.last_used_time: float = 0.0

        # Rolling window request timestamps and token counts (last 60 seconds)
        self._request_timestamps: List[float] = []
        self._token_timestamps: List[Tuple[float, int]] = []

    def is_available(self, current_time: Optional[float] = None) -> bool:
        now = current_time or time.time()
        if self.state == KeyState.RETIRED:
            return False

        if self.state == KeyState.COOLING_DOWN:
            if now >= self.cooldown_until:
                self.state = KeyState.ACTIVE
                self.cooldown_until = 0.0
                self.consecutive_failures = 0
            else:
                return False

        # Clean rolling 60s window
        self._clean_window(now)

        # Check RPM and TPM headroom
        current_rpm = len(self._request_timestamps)
        current_tpm = sum(tokens for _, tokens in self._token_timestamps)

        if current_rpm >= self.rpm_budget:
            return False
        if current_tpm >= self.tpm_budget:
            return False

        return True

    def _clean_window(self, now: float):
        cutoff = now - 60.0
        self._request_timestamps = [t for t in self._request_timestamps if t > cutoff]
        self._token_timestamps = [(t, tok) for t, tok in self._token_timestamps if t > cutoff]

    def record_usage(self, estimated_tokens: int = 500):
        now = time.time()
        self.last_used_time = now
        self.total_requests += 1
        self.total_tokens += estimated_tokens
        self.consecutive_failures = 0
        self._request_timestamps.append(now)
        self._token_timestamps.append((now, estimated_tokens))

    def trigger_cooldown(self, retry_after_sec: float = 15.0, reason: str = "429 Rate Limit"):
        now = time.time()
        self.state = KeyState.COOLING_DOWN
        self.cooldown_until = now + max(2.0, retry_after_sec)
        self.consecutive_failures += 1

    def retire_permanently(self, reason: str = "401/403 Invalid API Key"):
        self.state = KeyState.RETIRED
        self.cooldown_until = float("inf")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key_id": self.key_id,
            "masked_key": f"{self.secret_key[:6]}...{self.secret_key[-4:]}" if len(self.secret_key) > 10 else "***",
            "state": self.state,
            "requests_last_minute": len(self._request_timestamps),
            "tokens_last_minute": sum(t for _, t in self._token_timestamps),
            "total_requests": self.total_requests,
            "total_tokens": self.total_tokens,
            "cooling_remaining_sec": max(0.0, round(self.cooldown_until - time.time(), 1)) if self.state == KeyState.COOLING_DOWN else 0
        }


class KeyPoolRateLimitError(Exception):
    """Raised when every key in the pool is exhausted/cooling down."""
    def __init__(self, retry_after_sec: float, message: Optional[str] = None):
        self.retry_after_sec = max(1.0, round(retry_after_sec, 1))
        msg = message or f"All LLM API keys are currently rate-limited. Please retry in {self.retry_after_sec}s."
        super().__init__(msg)


class LLMKeyPool:
    """Manages pool of LLM API keys with least-recently-used selection and automatic failover."""

    def __init__(self, keys: Optional[List[str]] = None, rpm_budget: int = 30, tpm_budget: int = 60000):
        self.rpm_budget = int(get_env("GROQ_RPM_PER_KEY", str(rpm_budget)))
        self.tpm_budget = int(get_env("GROQ_TPM_PER_KEY", str(tpm_budget)))
        self.keys: List[ManagedKey] = []
        self._load_keys(keys)

    def _load_keys(self, direct_keys: Optional[List[str]] = None):
        raw_keys = []
        if direct_keys:
            raw_keys.extend(direct_keys)

        # GROQ_API_KEYS (comma-separated)
        env_keys = get_env("GROQ_API_KEYS")
        if env_keys:
            raw_keys.extend([k.strip() for k in env_keys.split(",") if k.strip()])

        # GROQ_API_KEY (single default)
        single_key = get_env("GROQ_API_KEY")
        if single_key and single_key not in raw_keys:
            raw_keys.append(single_key)

        # GROQ_API_KEY_1, GROQ_API_KEY_2, etc.
        for i in range(1, 20):
            k = get_env(f"GROQ_API_KEY_{i}")
            if k and k not in raw_keys:
                raw_keys.append(k)

        # De-duplicate while preserving order
        seen = set()
        unique_keys = []
        for rk in raw_keys:
            if rk and rk not in seen:
                seen.add(rk)
                unique_keys.append(rk)

        self.keys = [
            ManagedKey(f"key-{idx + 1}", secret, self.rpm_budget, self.tpm_budget)
            for idx, secret in enumerate(unique_keys)
        ]

    def add_key(self, secret_key: str):
        if any(k.secret_key == secret_key for k in self.keys):
            return
        new_id = f"key-{len(self.keys) + 1}"
        self.keys.append(ManagedKey(new_id, secret_key, self.rpm_budget, self.tpm_budget))

    def acquire_key(self) -> ManagedKey:
        """
        Acquire the next available healthy key using Least-Recently-Used (LRU) policy.
        Raises KeyPoolRateLimitError if all keys are cooling or exhausted.
        """
        if not self.keys:
            raise ValueError("No LLM API keys configured. Set GROQ_API_KEYS or GROQ_API_KEY in .env.")

        now = time.time()
        available_keys = [k for k in self.keys if k.is_available(now)]

        if available_keys:
            # Pick least-recently-used key
            available_keys.sort(key=lambda k: k.last_used_time)
            chosen = available_keys[0]
            chosen.record_usage()
            return chosen

        # If no key is available, check cooldowns
        active_candidates = [k for k in self.keys if k.state != KeyState.RETIRED]
        if not active_candidates:
            raise ValueError("All configured API keys have been permanently retired (401/403 invalid credentials).")

        # Find minimum wait time among cooling keys
        min_cooldown = min((k.cooldown_until - now for k in active_candidates), default=10.0)
        min_wait_sec = max(1.0, min_cooldown)
        raise KeyPoolRateLimitError(min_wait_sec)

    def handle_error(self, key: ManagedKey, exception: Exception):
        """
        Inspect error and apply cooldown, retirement, or retry logic.
        """
        err_msg = str(exception).lower()

        # 1. 401 / 403 Invalid API key
        if "401" in err_msg or "403" in err_msg or "invalid api key" in err_msg or "unauthorized" in err_msg:
            key.retire_permanently(reason="401/403 Invalid API Key")
            return

        # 2. 429 Rate Limit
        if "429" in err_msg or "rate limit" in err_msg or "too many requests" in err_msg:
            retry_sec = self._parse_retry_after(str(exception))
            key.trigger_cooldown(retry_after_sec=retry_sec, reason="429 Rate Limit")
            return

        # 3. 413 / Token Limit Exceeded
        if "413" in err_msg or "token" in err_msg and "limit" in err_msg:
            key.trigger_cooldown(retry_after_sec=60.0, reason="Token Limit Exhaustion")
            return

        # 4. Transient network / 5xx error
        if key.consecutive_failures >= 3:
            key.trigger_cooldown(retry_after_sec=30.0, reason="Repeated Failures")
        else:
            key.consecutive_failures += 1

    @staticmethod
    def _parse_retry_after(error_str: str) -> float:
        """Extract retry-after seconds from error message if available."""
        # e.g., "try again in 12.5s" or "Retry-After: 15"
        m = re.search(r"(?:try again in|retry-after:?)\s*(\d+(?:\.\d+)?)s?", error_str, re.IGNORECASE)
        if m:
            try:
                return float(m.group(1))
            except Exception:
                pass
        return 15.0

    def get_stats(self) -> List[Dict[str, Any]]:
        """Return pool health and utilization statistics for audit and observability."""
        return [k.to_dict() for k in self.keys]
