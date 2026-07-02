from __future__ import annotations

import difflib
import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DiffSegment:
    text: str
    missing: bool = False


SENTENCE_RE = re.compile(r"[^。！？!?；;\n]+[。！？!?；;]?|\n+")


def split_sentences(text: str) -> list[str]:
    parts = [part.strip() for part in SENTENCE_RE.findall(text) if part.strip()]
    return parts or ([text.strip()] if text.strip() else [])


def normalize_for_compare(text: str) -> str:
    return re.sub(r"\s+", "", text).casefold()


def sentence_similarity(left: str, right: str) -> float:
    return difflib.SequenceMatcher(None, normalize_for_compare(left), normalize_for_compare(right)).ratio()


def missing_reference_sentences(user_answer: str, reference: str, threshold: float = 0.62) -> list[str]:
    user_sentences = split_sentences(user_answer)
    missing: list[str] = []
    for ref_sentence in split_sentences(reference):
        best = 0.0
        for user_sentence in user_sentences:
            best = max(best, sentence_similarity(ref_sentence, user_sentence))
        if best < threshold:
            missing.append(ref_sentence)
    return missing


def reference_diff_segments(user_answer: str, reference: str, threshold: float = 0.62) -> list[DiffSegment]:
    user_sentences = split_sentences(user_answer)
    segments: list[DiffSegment] = []
    for index, ref_sentence in enumerate(split_sentences(reference)):
        best = 0.0
        for user_sentence in user_sentences:
            best = max(best, sentence_similarity(ref_sentence, user_sentence))
        if index:
            segments.append(DiffSegment("\n"))
        segments.append(DiffSegment(ref_sentence, missing=best < threshold))
    return segments
