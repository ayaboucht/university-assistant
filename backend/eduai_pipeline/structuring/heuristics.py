"""Heading detection heuristics for hierarchical structuring."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from models.logical_block import LogicalBlock
from models.page import Page

_NUMBERING_RE = re.compile(
    r"^\s*(?:"
    r"(?P<part>Partie|Part|Chapter|Chapitre|Section|Sous-section)\s+"
    r"(?P<label>[\dIVXLCDMivxlcdm]+(?:\.\d+)*)"
    r"|"
    r"(?P<dots>\d+(?:\.\d+){0,5})"
    r")"
    r"(?:[.)\s:-—–]+|\s+)(?P<title>\S.*)?$"
)
_KEYWORD_LEVELS: tuple[tuple[re.Pattern[str], int, str], ...] = (
    (re.compile(r"^\s*(Title|Titre principal)\b", re.I), 0, "title"),
    (re.compile(r"^\s*(Part|Partie)\b", re.I), 0, "chapter"),
    (re.compile(r"^\s*(Chapter|Chapitre)\b", re.I), 0, "chapter"),
    (re.compile(r"^\s*(Section)\b", re.I), 1, "section"),
    (re.compile(r"^\s*(Subsection|Sous-section|Sous section)\b", re.I), 2, "subsection"),
    (re.compile(r"^\s*(Introduction|Conclusion|References|Références|Bibliography|Annexes?|Appendix)\b", re.I), 0, "chapter"),
)

# --------------------------------------------------------------------
# Negative heading patterns
# --------------------------------------------------------------------

_BAD_PATTERNS = (
    re.compile(r"\bdoi\b", re.I),
    re.compile(r"\bissn\b", re.I),
    re.compile(r"\bsciencedirect\b", re.I),
    re.compile(r"\belsevier\b", re.I),
    re.compile(r"\bspringer\b", re.I),
    re.compile(r"\bjournal\b", re.I),
    re.compile(r"\bcopyright\b", re.I),
    re.compile(r"\ball rights reserved\b", re.I),
    re.compile(r"\bkeywords?\b", re.I),
    re.compile(r"\babstract\b", re.I),
    re.compile(r"\breceived\b", re.I),
    re.compile(r"\baccepted\b", re.I),
    re.compile(r"\bpublished\b", re.I),
    re.compile(r"\bappendix\b", re.I),
    re.compile(r"\breferences?\b", re.I),
    re.compile(r"\bbibliography\b", re.I),
    re.compile(r"\bfigure\s+\d+", re.I),
    re.compile(r"\btable\s+\d+", re.I),
    re.compile(r"https?://", re.I),
    re.compile(r"www\.", re.I),
    re.compile(r"\S+@\S+", re.I),
)


@dataclass(frozen=True, slots=True)
class HeadingSignal:
    """Aggregated heading classification for a logical block.

    Attributes:
        is_heading: Whether the block should open a section.
        level: Outline level when ``is_heading`` is true.
        role: Semantic role label (title/chapter/section/subsection).
        score: Confidence score used for ranking.
        title: Normalized heading title text.
    """

    is_heading: bool
    level: int
    role: str
    score: float
    title: str


class HeadingHeuristics:
    """Combine numbering, keywords, font, emphasis, and position signals."""

    def __init__(self, pages: list[Page], content_type: str = "article") -> None:
        """Initialize heuristics with page geometry context.

        Args:
            pages: Source pages used for position and height lookups.
            content_type: The document's content type category.
        """
        self._pages = {page.number: page for page in pages}
        self._font_sizes = self._collect_font_sizes(pages)
        self.content_type = content_type

    def classify(self, block: LogicalBlock) -> HeadingSignal:
        """Classify a block as heading or body content.

        Args:
            block: Logical block from the parser.

        Returns:
            Heading signal with level/role/score.
        """
        raw = block.text.strip("\n")
        title = raw.strip()
        if not title:
            return HeadingSignal(False, 0, "body", 0.0, "")

        score = 0.0
        level: int | None = None
        role = "section"

        # Détection spécifique aux documents pédagogiques
        if self.content_type != "article":
            import re
            m0 = re.match(r"^\s*(Chapitre|Chapter|Module|Partie|Part)\b\s*([\dIVXLCDMivxlcdm]+)?", title, re.IGNORECASE)
            m1 = re.match(r"^\s*(TD|TP|Travaux\s+Dirigés|Travaux\s+Pratiques|Atelier|Lab|QCM|Examen|Contrôle|Evaluation)\b\s*([\dIVXLCDMivxlcdm]+)?", title, re.IGNORECASE)
            m2 = re.match(r"^\s*(Exercice|Problème|Question|Correction|Corrigé|Solution|Exo)\b\s*([\dIVXLCDMivxlcdm]+)?", title, re.IGNORECASE)
            
            ped_match = None
            ped_level = None
            ped_role = None
            
            if m0:
                ped_level = 0
                ped_role = "chapter"
                ped_match = m0
            elif m1:
                ped_level = 0
                ped_role = "chapter"
                ped_match = m1
            elif m2:
                ped_level = 1
                ped_role = "section"
                ped_match = m2
                
            if ped_match:
                score += 5.0
                level = ped_level
                role = ped_role

        numbering_level = self._numbering_level(title)
        if numbering_level is not None:
            score += 4.0
            level = numbering_level
            role = self._role_for_level(numbering_level)

        keyword_level, keyword_role, keyword_score = self._keyword_signal(title)
        if keyword_level is not None:
            score += keyword_score
            if level is None or keyword_level < level:
                level = keyword_level
            role = keyword_role

        font_score, font_level = self._font_signal(block)
        score += font_score
        if font_level is not None and level is None:
            level = font_level

        emphasis_score = self._emphasis_signal(block, title)
        score += emphasis_score

        negative_score = self._negative_signal(title)
        score -= negative_score

        position_score, position_is_title = self._position_signal(block)
        score += position_score
        if position_is_title and (level is None or level > 0):
            if score >= 3.0:
                level = 0
                role = "title"

        short_line = len(title) <= 120 and "\n" not in title
        if short_line:
            score += 0.5
        else:
            score -= 1.5

        # Body paragraphs are rarely headings.
        if len(title) > 200 or title.count("\n") >= 2:
            return HeadingSignal(False, 0, "body", score, title)

        is_heading = score >= 3.0 and level is not None
        if not is_heading and numbering_level is not None:
            is_heading = True
            level = numbering_level
        if not is_heading and keyword_level is not None and score >= 2.5:
            is_heading = True
            level = keyword_level

        if not is_heading:
            return HeadingSignal(False, 0, "body", score, title)

        assert level is not None
        return HeadingSignal(True, level, role, score, title)

    def detect_main_title(self, blocks: list[LogicalBlock]) -> HeadingSignal | None:
        """Pick the strongest document-title signal on the first page.

        Chapters and numbered headings are intentionally excluded so they
        remain outline nodes rather than the document title.

        Args:
            blocks: Document blocks in order.

        Returns:
            Best title signal, or ``None`` when not found.
        """
        candidates: list[HeadingSignal] = []
        for block in blocks:
            if block.page_number > 1:
                break
            text = block.text.strip()
            if not text or "\n" in text or len(text) > 120:
                continue
            if self._numbering_level(text) is not None:
                continue

            signal = self.classify(block)
            position_score, position_is_title = self._position_signal(block)
            upper = self._mostly_upper(text)

            if signal.role == "title" or position_is_title or upper:
                score = signal.score + position_score
                if upper:
                    score += 1.0
                if signal.role in {"chapter", "section", "subsection"} and not (
                    position_is_title or upper
                ):
                    continue
                candidates.append(
                    HeadingSignal(True, 0, "title", score, text)
                )
        if not candidates:
            return None
        return max(candidates, key=lambda item: item.score)

    @staticmethod
    def _numbering_level(title: str) -> int | None:
        """Infer outline level from leading numbering.

        Args:
            title: Candidate heading text.

        Returns:
            Zero-based level, or ``None``.
        """
        match = _NUMBERING_RE.match(title)
        if not match:
            return None
        if match.group("part"):
            keyword = match.group("part").lower()
            dots = match.group("label") or ""
            depth = dots.count(".")
            if keyword in {"partie", "part", "chapter", "chapitre"}:
                return 0 + depth
            if keyword == "section":
                return 1 + depth
            if keyword.startswith("sous"):
                return 2 + depth
            return 1 + depth
        dots = match.group("dots") or ""
        return dots.count(".")

    @staticmethod
    def _keyword_signal(title: str) -> tuple[int | None, str, float]:
        """Detect keyword-based heading cues.

        Args:
            title: Candidate heading text.

        Returns:
            ``(level, role, score)``.
        """
        for pattern, level, role in _KEYWORD_LEVELS:
            if pattern.search(title):
                return level, role, 3.5
        return None, "section", 0.0

    def _font_signal(self, block: LogicalBlock) -> tuple[float, int | None]:
        """Score heading likelihood from font size metadata.

        Args:
            block: Logical block.

        Returns:
            ``(score, inferred_level)``.
        """
        font_size = self._as_float(block.metadata.extras.get("font_size"))
        if font_size is None or not self._font_sizes:
            return 0.0, None
        median = sorted(self._font_sizes)[len(self._font_sizes) // 2]
        if median <= 0:
            return 0.0, None
        ratio = font_size / median
        if ratio >= 1.8:
            return 3.0, 0
        if ratio >= 1.4:
            return 2.5, 1
        if ratio >= 1.2:
            return 2.0, 2
        return 0.0, None

    def _emphasis_signal(self, block: LogicalBlock, title: str) -> float:
        """Score bold / uppercase emphasis cues.

        Args:
            block: Logical block.
            title: Candidate heading text.

        Returns:
            Emphasis score contribution.
        """
        score = 0.0
        if bool(block.metadata.extras.get("bold")):
            score += 1.5
        if bool(block.metadata.extras.get("italic")) and len(title) <= 80:
            score += 0.5
        if self._mostly_upper(title) and len(title) <= 80:
            score += 2.0
        return score

    def _negative_signal(self, title: str) -> float:
        """
        Penalize texts that look like scientific headers,
        URLs, DOI, figures, tables, etc.
        """
        penalty = 0.0
        
        # Si c'est un document pédagogique, on ne pénalise pas les mots-clés courants
        relaxed_patterns = _BAD_PATTERNS
        if self.content_type != "article":
            exclude_keywords = {"abstract", "keywords?", "references?", "bibliography", "appendix"}
            relaxed_patterns = [
                pat for pat in _BAD_PATTERNS 
                if not any(k in pat.pattern for k in exclude_keywords)
            ]

        for pattern in relaxed_patterns:
            if pattern.search(title):
                penalty += 6.0

        return penalty

    def _position_signal(self, block: LogicalBlock) -> tuple[float, bool]:
        """Score top-of-page position as a title cue.

        Args:
            block: Logical block.

        Returns:
            ``(score, likely_main_title)``.
        """
        bbox = block.bounding_box
        page = self._pages.get(block.page_number)
        if bbox is None or page is None or not page.height:
            # Fallback: first blocks on page 1.
            if block.page_number == 1 and block.order <= 2:
                return 1.0, False
            return 0.0, False
        relative = bbox.y0 / float(page.height)
        if relative <= 0.12 and block.page_number == 1:
            return 2.5, True
        if relative <= 0.18:
            return 1.5, False
        return 0.0, False

    @staticmethod
    def _role_for_level(level: int) -> str:
        """Map outline level to a semantic role.

        Args:
            level: Zero-based outline level.

        Returns:
            Role label.
        """
        if level <= 0:
            return "chapter"
        if level == 1:
            return "section"
        return "subsection"

    @staticmethod
    def _mostly_upper(text: str) -> bool:
        """Return whether alphabetic characters are mostly uppercase.

        Args:
            text: Candidate text.

        Returns:
            ``True`` when uppercase ratio is high.
        """
        letters = [char for char in text if char.isalpha()]
        if len(letters) < 3:
            return False
        upper = sum(1 for char in letters if char.isupper())
        return (upper / len(letters)) >= 0.8

    @staticmethod
    def _as_float(value: Any) -> float | None:
        """Convert a metadata value to float when possible.

        Args:
            value: Raw metadata value.

        Returns:
            Float value or ``None``.
        """
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _collect_font_sizes(pages: list[Page]) -> list[float]:
        """Collect font sizes advertised on page metadata extras.

        Args:
            pages: Document pages.

        Returns:
            List of font sizes when present.
        """
        sizes: list[float] = []
        for page in pages:
            raw = page.metadata.extras.get("font_sizes")
            if isinstance(raw, list):
                for item in raw:
                    try:
                        sizes.append(float(item))
                    except (TypeError, ValueError):
                        continue
        return sizes
