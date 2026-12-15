"""Lightweight 80% ASD-STE100 linter for Provenant briefs, docs, and UI copy."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

BANNED_BUZZWORDS: tuple[str, ...] = (
    "leverage",
    "leveraging",
    "utilize",
    "utilizing",
    "seamless",
    "seamlessly",
    "empower",
    "empowering",
    "paradigm",
    "holistic",
    "synergy",
    "delve",
    "facilitate",
    "cutting-edge",
    "next-generation",
    "game-changer",
    "revolutionize",
    "unlock",
    "epistemic",
    "sub-agentic",
    "commence",
    "terminate",
    "harness orchestration",
    "in today's fast-paced",
)

RISK_QUALIFIERS: tuple[str, ...] = (
    "insufficient information",
    "not verified",
    "unverified",
    "superseded",
    "requires approval",
    "hard-locked",
    "human approval required",
    "unless",
    "only if",
    "may not",
    "cannot",
)

# Domain states that look passive grammatically but are exact factual predicates.
ALLOWED_STATE_PARTICIPLES: frozenset[str] = frozenset({
    "verified",
    "superseded",
    "locked",
    "hard-locked",
    "sanctioned",
    "fined",
    "charged",
    "acquired",
    "retired",
    "abstained",
    "rejected",
    "approved",
    "flagged",
    "connected",
    "isolated",
    "cached",
    "redacted",
    "required",
})

_CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`]+`")
_CITATION_RE = re.compile(r"\[\d+\]")
_NUMBER_OR_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d+(?:\.\d+)?%?\b")
_ABBREV_RE = re.compile(
    r"\b(?:U\.S|U\.K|Inc|Corp|Ltd|Co|Dr|Mr|Ms|Mrs|St|No|vs|e\.g|i\.e)\.",
    re.IGNORECASE,
)
_PASSIVE_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+([a-z]+(?:ed|en))\b",
    re.IGNORECASE,
)
_BUZZWORD_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(w) for w in BANNED_BUZZWORDS) + r")\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LintIssue:
    severity: str  # "error" | "warn"
    code: str
    message: str
    excerpt: str = ""


@dataclass
class LintResult:
    ok: bool
    errors: list[LintIssue] = field(default_factory=list)
    warnings: list[LintIssue] = field(default_factory=list)
    sentence_count: int = 0
    max_sentence_words: int = 0


def _strip_code_and_markdown(text: str) -> str:
    cleaned = _CODE_FENCE_RE.sub("\n", text)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    return cleaned


def _split_sentences(paragraph: str) -> list[str]:
    # Protect decimals, abbreviations, and citations before splitting.
    masked = re.sub(r"(?<=\d)\.(?=\d)", "<DOT>", paragraph)
    masked = _ABBREV_RE.sub(lambda m: m.group(0).replace(".", "<DOT>"), masked)
    parts = re.split(r"(?<=[.!?。！？])\s+", masked.strip())
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


def _word_count(sentence: str) -> int:
    plain = _INLINE_CODE_RE.sub("CODE", sentence)
    plain = _CITATION_RE.sub("", plain)
    return len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", plain))


def _extract_invariants(text: str) -> tuple[set[str], set[str], set[str]]:
    citations = set(_CITATION_RE.findall(text))
    no_cites = _CITATION_RE.sub("", text)
    numbers_dates = set(_NUMBER_OR_DATE_RE.findall(no_cites))
    lower = text.lower()
    qualifiers = {
        q for q in RISK_QUALIFIERS if re.search(rf"\b{re.escape(q)}\b", lower)
    }
    return citations, numbers_dates, qualifiers


def lint_ste100(
    text: str,
    *,
    source_text: str | None = None,
    max_desc_words: int = 25,
    max_step_words: int = 20,
    max_sentences_per_para: int = 6,
    strict_warnings: bool = False,
) -> LintResult:
    """Validate text against 80% ASD-STE100 rules and optional source invariants.

    Args:
        text: The analyst brief, doc, or UI copy to check.
        source_text: Optional pre-rewrite text. When provided, hard-fails if any
            [n] citation, number/date, or risk qualifier is missing from `text`.
        max_desc_words: Max words for descriptive sentences (default 25).
        max_step_words: Max words for numbered/bulleted instructions (default 20).
        max_sentences_per_para: Max sentences per paragraph (default 6).
        strict_warnings: Treat warnings (e.g., passive voice) as failures.
    """
    errors: list[LintIssue] = []
    warnings: list[LintIssue] = []

    prose = _strip_code_and_markdown(text)

    # 1. Zero AI buzzwords / corporate slop (hard error)
    for match in _BUZZWORD_RE.finditer(prose):
        errors.append(
            LintIssue(
                severity="error",
                code="BANNED_BUZZWORD",
                message=f"Remove buzzword '{match.group(0)}'. Use a plain word.",
                excerpt=match.group(0),
            )
        )

    # 2. Paragraph, sentence length, and passive-voice checks
    total_sentences = 0
    max_words_seen = 0

    for block in re.split(r"\n\s*\n", prose):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        # Skip markdown tables and headings
        if all(ln.startswith(("#", "|", "---", ">")) for ln in lines):
            continue

        for line in lines:
            if line.startswith(("#", "|", "---")):
                continue
            is_step = bool(re.match(r"^(?:[-*]|\d+\.)\s+", line))
            clean_line = re.sub(r"^(?:[-*]|\d+\.)\s+", "", line)
            sentences = _split_sentences(clean_line)
            total_sentences += len(sentences)

            if not is_step and len(sentences) > max_sentences_per_para:
                errors.append(
                    LintIssue(
                        severity="error",
                        code="PARAGRAPH_TOO_LONG",
                        message=(
                            f"Paragraph has {len(sentences)} sentences "
                            f"(max {max_sentences_per_para})."
                        ),
                        excerpt=clean_line[:90],
                    )
                )

            word_limit = max_step_words if is_step else max_desc_words
            for sent in sentences:
                wc = _word_count(sent)
                max_words_seen = max(max_words_seen, wc)
                if wc > word_limit:
                    errors.append(
                        LintIssue(
                            severity="error",
                            code="SENTENCE_TOO_LONG",
                            message=(
                                f"Sentence has {wc} words (max {word_limit})."
                            ),
                            excerpt=sent[:100],
                        )
                    )

                for pm in _PASSIVE_RE.finditer(sent):
                    participle = pm.group(1).lower()
                    if participle not in ALLOWED_STATE_PARTICIPLES:
                        warnings.append(
                            LintIssue(
                                severity="warn",
                                code="PASSIVE_VOICE",
                                message=f"Rewrite passive phrase '{pm.group(0)}' in active voice.",
                                excerpt=sent[:100],
                            )
                        )

    # 3. 100% Citation, Number/Date, and Risk Qualifier preservation check
    if source_text is not None:
        src_cites, src_nums, src_quals = _extract_invariants(source_text)
        out_cites, out_nums, out_quals = _extract_invariants(text)

        missing_cites = sorted(src_cites - out_cites)
        if missing_cites:
            errors.append(
                LintIssue(
                    severity="error",
                    code="DROPPED_CITATION",
                    message=f"Dropped citations: {', '.join(missing_cites)}.",
                )
            )

        missing_nums = sorted(src_nums - out_nums)
        if missing_nums:
            errors.append(
                LintIssue(
                    severity="error",
                    code="DROPPED_NUMBER_OR_DATE",
                    message=f"Dropped numbers/dates: {', '.join(missing_nums)}.",
                )
            )

        missing_quals = sorted(src_quals - out_quals)
        if missing_quals:
            errors.append(
                LintIssue(
                    severity="error",
                    code="DROPPED_QUALIFIER",
                    message=f"Dropped risk qualifiers: {', '.join(missing_quals)}.",
                )
            )

    ok = not errors and (not strict_warnings or not warnings)
    return LintResult(
        ok=ok,
        errors=errors,
        warnings=warnings,
        sentence_count=total_sentences,
        max_sentence_words=max_words_seen,
    )


def main(argv: list[str]) -> int:
    if not argv:
        print("Usage: python src/provenant/ste_linter.py <file1> [file2 ...]")
        return 2

    failed = False
    for raw_path in argv:
        path = Path(raw_path)
        res = lint_ste100(path.read_text(encoding="utf-8"))
        status = "PASS" if res.ok else "FAIL"
        print(
            f"[{status}] {path} — {res.sentence_count} sentences, "
            f"max {res.max_sentence_words} words, "
            f"{len(res.errors)} errors, {len(res.warnings)} warnings"
        )
        for issue in res.errors + res.warnings:
            print(f"  {issue.severity.upper()} [{issue.code}] {issue.message}")
        if not res.ok:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
