"""
Unit tests for LLM Key Pool and Rotation Manager (FR-KEY-1..11).
"""

import time
import unittest
from rag_generator.key_pool import LLMKeyPool, KeyState, KeyPoolRateLimitError


class TestKeyPool(unittest.TestCase):

    def test_key_pool_lru_rotation(self):
        pool = LLMKeyPool(keys=["key_A", "key_B", "key_C"], rpm_budget=10)
        self.assertEqual(len(pool.keys), 3)

        # Acquire key 1 -> should be key-1
        k1 = pool.acquire_key()
        self.assertEqual(k1.secret_key, "key_A")

        # Acquire key 2 -> should rotate to key-2 (LRU)
        k2 = pool.acquire_key()
        self.assertEqual(k2.secret_key, "key_B")

        # Acquire key 3 -> should rotate to key-3 (LRU)
        k3 = pool.acquire_key()
        self.assertEqual(k3.secret_key, "key_C")

        # Acquire key 4 -> should cycle back to key-1
        k4 = pool.acquire_key()
        self.assertEqual(k4.secret_key, "key_A")

    def test_rate_limit_cooldown(self):
        pool = LLMKeyPool(keys=["key_1", "key_2"], rpm_budget=10)

        # Trigger rate limit on key_1
        k1 = pool.keys[0]
        fake_429 = Exception("Error code: 429 - rate limit reached. Please try again in 5.0s.")
        pool.handle_error(k1, fake_429)

        self.assertEqual(k1.state, KeyState.COOLING_DOWN)

        # Next acquisition should skip key_1 and automatically use key_2
        chosen = pool.acquire_key()
        self.assertEqual(chosen.secret_key, "key_2")

    def test_permanent_retirement_on_401(self):
        pool = LLMKeyPool(keys=["bad_key", "good_key"], rpm_budget=10)

        bad_k = pool.keys[0]
        fake_401 = Exception("Error code: 401 - Invalid API Key provided.")
        pool.handle_error(bad_k, fake_401)

        self.assertEqual(bad_k.state, KeyState.RETIRED)

        # Should never return retired key
        chosen = pool.acquire_key()
        self.assertEqual(chosen.secret_key, "good_key")

    def test_all_keys_exhausted_raises_error(self):
        pool = LLMKeyPool(keys=["key_X"], rpm_budget=10)
        k = pool.keys[0]
        pool.handle_error(k, Exception("429 Too Many Requests, try again in 8s"))

        with self.assertRaises(KeyPoolRateLimitError) as ctx:
            pool.acquire_key()

        self.assertGreaterEqual(ctx.exception.retry_after_sec, 1.0)


if __name__ == "__main__":
    unittest.main()
