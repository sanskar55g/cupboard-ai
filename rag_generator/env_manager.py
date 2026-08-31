"""
Environment variable manager for DataChat.
Handles reading and safely writing/updating .env files without erasing comments or other keys.
"""

import os
from typing import Dict, Optional


def find_env_file(start_path: str = ".") -> str:
    """Find .env file in current or parent directories, defaulting to start_path/.env."""
    current = os.path.abspath(start_path)
    while True:
        candidate = os.path.join(current, ".env")
        if os.path.exists(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return os.path.join(os.path.abspath(start_path), ".env")


def load_env(filepath: Optional[str] = None) -> Dict[str, str]:
    """
    Load environment variables from .env file into os.environ and return dictionary.
    """
    target = filepath or find_env_file()
    env_vars: Dict[str, str] = {}
    if not os.path.exists(target):
        return env_vars

    with open(target, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip()
                # Remove surrounding quotes if present
                if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                    val = val[1:-1]
                env_vars[key] = val
                # Set in os.environ if not already set or to refresh
                os.environ[key] = val

    return env_vars


def get_env(key: str, default: Optional[str] = None, filepath: Optional[str] = None) -> Optional[str]:
    """Get an environment variable, loading .env if not present in os.environ."""
    if key in os.environ:
        return os.environ[key]
    load_env(filepath)
    return os.environ.get(key, default)


def save_env_batch(updates: Dict[str, str], filepath: Optional[str] = None) -> str:
    """
    Safely update or append variables into the .env file while preserving existing lines.
    Returns path to the modified .env file.
    """
    target = filepath or find_env_file()
    lines = []
    keys_updated = set()

    if os.path.exists(target):
        with open(target, "r", encoding="utf-8") as f:
            lines = f.readlines()

    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k, _, _ = stripped.partition("=")
            k = k.strip()
            if k in updates:
                new_lines.append(f"{k}={updates[k]}\n")
                keys_updated.add(k)
                os.environ[k] = str(updates[k])
                continue
        new_lines.append(line)

    # Append any keys that were not already in the file
    if new_lines and not new_lines[-1].endswith("\n"):
        new_lines[-1] += "\n"

    for k, v in updates.items():
        if k not in keys_updated:
            new_lines.append(f"{k}={v}\n")
            os.environ[k] = str(v)

    with open(target, "w", encoding="utf-8") as f:
        f.writelines(new_lines)

    return target


def set_env_variable(key: str, value: str, filepath: Optional[str] = None) -> str:
    """Convenience function to set a single environment variable."""
    return save_env_batch({key: value}, filepath)
