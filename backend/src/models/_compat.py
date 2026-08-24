"""Python 3.9 compatibility shim — remove once Lambda runtime is upgraded to 3.11+."""
from __future__ import annotations

try:
    from enum import StrEnum as _StrEnum
    StrEnum = _StrEnum
except ImportError:
    from enum import Enum

    class StrEnum(str, Enum):  # type: ignore[no-redef]
        pass


__all__ = ["StrEnum"]
