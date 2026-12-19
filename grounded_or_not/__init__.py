"""Grounded-or-not: check an AI answer against a reference document."""

from .checker import check, split_claims

__all__ = ["check", "split_claims"]
__version__ = "0.1.0"
