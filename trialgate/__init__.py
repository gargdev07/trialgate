"""Offline ML and agent evaluation checks. The root API exposes paired comparisons."""
from .core import assess, lock, replay

from .core import VERSION as __version__

__all__ = ["assess", "lock", "replay", "__version__"]
