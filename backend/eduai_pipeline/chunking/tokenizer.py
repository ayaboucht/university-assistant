"""Token counting abstractions for hierarchical chunking."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence


class TokenCounter(ABC):
    """Configurable tokenizer contract used by the chunker."""

    @abstractmethod
    def count(self, text: str) -> int:
        """Return the number of tokens in ``text``."""

    @abstractmethod
    def encode(self, text: str) -> list[int]:
        """Encode ``text`` into token ids."""

    @abstractmethod
    def decode(self, tokens: Sequence[int]) -> str:
        """Decode token ids back to text."""


class TiktokenCounter(TokenCounter):
    """``tiktoken``-backed token counter."""

    def __init__(self, encoding_name: str = "cl100k_base") -> None:
        """Initialize a tiktoken encoding.

        Args:
            encoding_name: Tiktoken encoding identifier.
        """
        import tiktoken

        self._encoding_name = encoding_name
        self._encoding = tiktoken.get_encoding(encoding_name)

    @property
    def encoding_name(self) -> str:
        """Return the configured encoding name."""
        return self._encoding_name

    def count(self, text: str) -> int:
        """Return the number of tokens in ``text``."""
        if not text:
            return 0
        return len(self._encoding.encode(text))

    def encode(self, text: str) -> list[int]:
        """Encode ``text`` into token ids."""
        if not text:
            return []
        return list(self._encoding.encode(text))

    def decode(self, tokens: Sequence[int]) -> str:
        """Decode token ids back to text."""
        if not tokens:
            return ""
        return self._encoding.decode(list(tokens))


class WhitespaceTokenCounter(TokenCounter):
    """Lightweight fallback tokenizer (whitespace split).

    Intended for tests or environments without ``tiktoken``.
    """

    def count(self, text: str) -> int:
        """Return whitespace-separated token count."""
        if not text or not text.strip():
            return 0
        return len(text.split())

    def encode(self, text: str) -> list[int]:
        """Encode by mapping whitespace tokens to stable hashes."""
        return [hash(token) & 0xFFFFFFFF for token in text.split()]

    def decode(self, tokens: Sequence[int]) -> str:
        """Decode is lossy for this fallback and returns a placeholder.

        Args:
            tokens: Token ids.

        Returns:
            Empty string when no tokens, otherwise a joined placeholder.
        """
        if not tokens:
            return ""
        return " ".join(f"tok{index}" for index, _ in enumerate(tokens))
