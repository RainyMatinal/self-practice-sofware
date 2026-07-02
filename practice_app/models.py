from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


class QuestionType(str, Enum):
    SINGLE = "single"
    MULTIPLE = "multiple"
    SHORT = "short"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_tags(tags: list[str] | str | None) -> list[str]:
    if tags is None:
        return []
    if isinstance(tags, str):
        parts = tags.replace("，", ",").split(",")
    else:
        parts = tags
    seen: set[str] = set()
    normalized: list[str] = []
    for raw in parts:
        tag = str(raw).strip()
        if tag and tag not in seen:
            seen.add(tag)
            normalized.append(tag)
    return normalized


@dataclass(slots=True)
class Question:
    type: QuestionType
    subject: str
    prompt: str
    options: list[str] = field(default_factory=list)
    correct_answers: list[int] = field(default_factory=list)
    short_answer: str = ""
    explanation: str = ""
    tags: list[str] = field(default_factory=list)
    source: str = ""
    id: str = field(default_factory=lambda: uuid4().hex)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def validate(self) -> None:
        if self.type not in set(QuestionType):
            raise ValueError("未知题型")
        if not self.prompt.strip():
            raise ValueError("题干不能为空")
        if not self.subject.strip():
            raise ValueError("科目不能为空")
        self.tags = normalize_tags(self.tags)
        self.options = [option.strip() for option in self.options if option.strip()]
        if self.type in {QuestionType.SINGLE, QuestionType.MULTIPLE}:
            if len(self.options) < 2:
                raise ValueError("选择题至少需要两个选项")
            if not self.correct_answers:
                raise ValueError("请选择正确答案")
            if self.type == QuestionType.SINGLE and len(self.correct_answers) != 1:
                raise ValueError("单选题只能有一个正确答案")
            option_count = len(self.options)
            deduped = sorted(set(int(index) for index in self.correct_answers))
            if any(index < 0 or index >= option_count for index in deduped):
                raise ValueError("正确答案超出了选项范围")
            self.correct_answers = deduped
            self.short_answer = ""
        else:
            if not self.short_answer.strip():
                raise ValueError("简答题参考答案不能为空")
            self.options = []
            self.correct_answers = []

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "subject": self.subject,
            "tags": self.tags,
            "prompt": self.prompt,
            "options": self.options,
            "correct_answers": self.correct_answers,
            "short_answer": self.short_answer,
            "explanation": self.explanation,
            "source": self.source,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Question":
        question = cls(
            id=str(payload.get("id") or uuid4().hex),
            type=QuestionType(str(payload.get("type", ""))),
            subject=str(payload.get("subject", "")).strip(),
            tags=normalize_tags(payload.get("tags", [])),
            prompt=str(payload.get("prompt", "")),
            options=[str(item) for item in payload.get("options", [])],
            correct_answers=[int(item) for item in payload.get("correct_answers", [])],
            short_answer=str(payload.get("short_answer", "")),
            explanation=str(payload.get("explanation", "")),
            source=str(payload.get("source", "")),
            created_at=str(payload.get("created_at") or utc_now_iso()),
            updated_at=str(payload.get("updated_at") or utc_now_iso()),
        )
        question.validate()
        return question


@dataclass(slots=True)
class QuestionStats:
    question_id: str
    attempts: int = 0
    correct: int = 0
    wrong: int = 0
    last_answer: Any = None
    last_attempt_at: str | None = None
    in_mistakes: bool = False

    @property
    def accuracy(self) -> float:
        if self.attempts == 0:
            return 0.0
        return self.correct / self.attempts


def answer_is_correct(question: Question, answer: list[int] | str | bool) -> bool:
    if question.type == QuestionType.SINGLE:
        return sorted(int(index) for index in answer) == question.correct_answers
    if question.type == QuestionType.MULTIPLE:
        return sorted(int(index) for index in answer) == question.correct_answers
    return bool(answer)
