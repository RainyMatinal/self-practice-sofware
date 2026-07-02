from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .config import SCHEMA_VERSION
from .models import Question, QuestionStats, QuestionType, utc_now_iso


class Storage:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.ensure_schema()

    def close(self) -> None:
        self.conn.close()

    def ensure_schema(self) -> None:
        self.conn.executescript(
            """
            PRAGMA journal_mode = WAL;

            CREATE TABLE IF NOT EXISTS questions (
                id TEXT PRIMARY KEY,
                type TEXT NOT NULL,
                subject TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                prompt TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_answers_json TEXT NOT NULL,
                short_answer TEXT NOT NULL,
                explanation TEXT NOT NULL,
                source TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS question_stats (
                question_id TEXT PRIMARY KEY,
                attempts INTEGER NOT NULL DEFAULT 0,
                correct INTEGER NOT NULL DEFAULT 0,
                wrong INTEGER NOT NULL DEFAULT 0,
                last_answer_json TEXT,
                last_attempt_at TEXT,
                in_mistakes INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def upsert_question(self, question: Question) -> Question:
        question.validate()
        now = utc_now_iso()
        if not question.created_at:
            question.created_at = now
        question.updated_at = now
        self.conn.execute(
            """
            INSERT INTO questions (
                id, type, subject, tags_json, prompt, options_json,
                correct_answers_json, short_answer, explanation, source,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                type = excluded.type,
                subject = excluded.subject,
                tags_json = excluded.tags_json,
                prompt = excluded.prompt,
                options_json = excluded.options_json,
                correct_answers_json = excluded.correct_answers_json,
                short_answer = excluded.short_answer,
                explanation = excluded.explanation,
                source = excluded.source,
                updated_at = excluded.updated_at
            """,
            (
                question.id,
                question.type.value,
                question.subject,
                json.dumps(question.tags, ensure_ascii=False),
                question.prompt,
                json.dumps(question.options, ensure_ascii=False),
                json.dumps(question.correct_answers, ensure_ascii=False),
                question.short_answer,
                question.explanation,
                question.source,
                question.created_at,
                question.updated_at,
            ),
        )
        self.conn.commit()
        return question

    def delete_question(self, question_id: str) -> None:
        self.conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
        self.conn.commit()

    def get_question(self, question_id: str) -> Question | None:
        row = self.conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
        return self._row_to_question(row) if row else None

    def list_questions(self, include_stats: bool = False) -> list[Question] | list[tuple[Question, QuestionStats]]:
        rows = self.conn.execute("SELECT * FROM questions ORDER BY updated_at DESC, created_at DESC").fetchall()
        questions = [self._row_to_question(row) for row in rows]
        if not include_stats:
            return questions
        return [(question, self.get_stats(question.id)) for question in questions]

    def list_subjects(self) -> list[str]:
        rows = self.conn.execute("SELECT DISTINCT subject FROM questions ORDER BY subject").fetchall()
        return [str(row["subject"]) for row in rows]

    def list_mistakes(self) -> list[tuple[Question, QuestionStats]]:
        rows = self.conn.execute(
            """
            SELECT q.*
            FROM questions q
            JOIN question_stats s ON s.question_id = q.id
            WHERE s.in_mistakes = 1
            ORDER BY s.last_attempt_at DESC
            """
        ).fetchall()
        return [(self._row_to_question(row), self.get_stats(row["id"])) for row in rows]

    def clear_mistakes(self) -> None:
        self.conn.execute("UPDATE question_stats SET in_mistakes = 0")
        self.conn.commit()

    def record_attempt(self, question_id: str, correct: bool, answer: Any) -> QuestionStats:
        now = utc_now_iso()
        self.conn.execute(
            """
            INSERT INTO question_stats (
                question_id, attempts, correct, wrong, last_answer_json,
                last_attempt_at, in_mistakes
            )
            VALUES (?, 1, ?, ?, ?, ?, ?)
            ON CONFLICT(question_id) DO UPDATE SET
                attempts = attempts + 1,
                correct = correct + excluded.correct,
                wrong = wrong + excluded.wrong,
                last_answer_json = excluded.last_answer_json,
                last_attempt_at = excluded.last_attempt_at,
                in_mistakes = excluded.in_mistakes
            """,
            (
                question_id,
                1 if correct else 0,
                0 if correct else 1,
                json.dumps(answer, ensure_ascii=False),
                now,
                0 if correct else 1,
            ),
        )
        self.conn.commit()
        return self.get_stats(question_id)

    def get_stats(self, question_id: str) -> QuestionStats:
        row = self.conn.execute(
            "SELECT * FROM question_stats WHERE question_id = ?",
            (question_id,),
        ).fetchone()
        if not row:
            return QuestionStats(question_id=question_id)
        return QuestionStats(
            question_id=str(row["question_id"]),
            attempts=int(row["attempts"]),
            correct=int(row["correct"]),
            wrong=int(row["wrong"]),
            last_answer=json.loads(row["last_answer_json"]) if row["last_answer_json"] else None,
            last_attempt_at=row["last_attempt_at"],
            in_mistakes=bool(row["in_mistakes"]),
        )

    def export_bank(self, path: Path) -> dict[str, Any]:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": SCHEMA_VERSION,
            "exported_at": utc_now_iso(),
            "questions": [question.to_dict() for question in self.list_questions()],
        }
        temp_path = path.with_suffix(path.suffix + ".tmp")
        temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temp_path.replace(path)
        self.set_metadata("last_export_path", str(path))
        self.set_metadata("last_exported_at", payload["exported_at"])
        return payload

    def import_bank(self, path: Path) -> int:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return self.import_bank_payload(payload)

    def import_bank_payload(self, payload: dict[str, Any]) -> int:
        questions = validate_bank_payload(payload)
        with self.conn:
            self.conn.execute("DELETE FROM questions")
            for question in questions:
                self.conn.execute(
                    """
                    INSERT INTO questions (
                        id, type, subject, tags_json, prompt, options_json,
                        correct_answers_json, short_answer, explanation, source,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        question.id,
                        question.type.value,
                        question.subject,
                        json.dumps(question.tags, ensure_ascii=False),
                        question.prompt,
                        json.dumps(question.options, ensure_ascii=False),
                        json.dumps(question.correct_answers, ensure_ascii=False),
                        question.short_answer,
                        question.explanation,
                        question.source,
                        question.created_at,
                        question.updated_at,
                    ),
                )
            self.conn.execute("REPLACE INTO metadata(key, value) VALUES (?, ?)", ("last_imported_at", utc_now_iso()))
        return len(questions)

    def set_metadata(self, key: str, value: str) -> None:
        self.conn.execute("REPLACE INTO metadata(key, value) VALUES (?, ?)", (key, value))
        self.conn.commit()

    def get_metadata(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else default

    @staticmethod
    def _row_to_question(row: sqlite3.Row) -> Question:
        payload = {
            "id": row["id"],
            "type": row["type"],
            "subject": row["subject"],
            "tags": json.loads(row["tags_json"]),
            "prompt": row["prompt"],
            "options": json.loads(row["options_json"]),
            "correct_answers": json.loads(row["correct_answers_json"]),
            "short_answer": row["short_answer"],
            "explanation": row["explanation"],
            "source": row["source"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        return Question.from_dict(payload)


def validate_bank_payload(payload: dict[str, Any]) -> list[Question]:
    if not isinstance(payload, dict):
        raise ValueError("题库文件不是有效对象")
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"题库版本不兼容，需要 schema_version={SCHEMA_VERSION}")
    raw_questions = payload.get("questions")
    if not isinstance(raw_questions, list):
        raise ValueError("题库缺少 questions 列表")

    questions: list[Question] = []
    seen: set[str] = set()
    for index, raw_question in enumerate(raw_questions, start=1):
        if not isinstance(raw_question, dict):
            raise ValueError(f"第 {index} 道题格式无效")
        try:
            question = Question.from_dict(raw_question)
        except Exception as exc:
            raise ValueError(f"第 {index} 道题格式错误：{exc}") from exc
        if question.id in seen:
            raise ValueError(f"题库存在重复题目 ID：{question.id}")
        seen.add(question.id)
        questions.append(question)
    return questions
