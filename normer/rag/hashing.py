"""File hashing utilities for cache invalidation."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Union


def calculate_file_hash(filepath: Union[str, Path]) -> str:
    """Calcula hash MD5 do arquivo para detectar mudanças no fonte."""
    hasher = hashlib.md5()
    with open(filepath, "rb") as fh:
        hasher.update(fh.read())
    return hasher.hexdigest()


def calculate_versioned_file_hash(filepath: Union[str, Path], version: str) -> str:
    """Calcula hash do arquivo incluindo a versão da estratégia de indexação."""
    return f"{version}:{calculate_file_hash(filepath)}"
