from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from practice_app.diffing import missing_reference_sentences, split_sentences
from practice_app.models import Question, QuestionType
from practice_app.storage import Storage, validate_bank_payload


class CoreTests(unittest.TestCase):
    def test_multiple_choice_requires_exact_match(self) -> None:
        question = Question(
            type=QuestionType.MULTIPLE,
            subject="Python",
            prompt="Pick both true statements.",
            options=["A", "B", "C"],
            correct_answers=[0, 2],
        )
        self.assertEqual(question.correct_answers, [0, 2])
        self.assertNotEqual([0], question.correct_answers)
        self.assertNotEqual([0, 1, 2], question.correct_answers)

    def test_short_answer_sentence_diff_marks_missing_sentence(self) -> None:
        reference = "本地使用 SQLite 保存数据。电脑端导出 JSON 后推送到 GitHub。手机端只拉取公开 JSON。"
        user = "本地使用 SQLite 保存数据。手机端只拉取公开 JSON。"
        missing = missing_reference_sentences(user, reference)
        self.assertEqual(missing, ["电脑端导出 JSON 后推送到 GitHub。"])

    def test_split_chinese_sentences(self) -> None:
        self.assertEqual(split_sentences("第一句。第二句！第三句"), ["第一句。", "第二句！", "第三句"])

    def test_export_and_import_bank_keeps_stats_safe(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = Storage(root / "source.db")
            target = Storage(root / "target.db")
            question = Question(
                type=QuestionType.SINGLE,
                subject="Math",
                tags=["tag"],
                prompt="1 + 1 = ?",
                options=["1", "2"],
                correct_answers=[1],
                explanation="Basic addition.",
                source="unit test",
            )
            source.upsert_question(question)
            source.record_attempt(question.id, True, [1])
            bank_path = root / "question_bank.json"
            payload = source.export_bank(bank_path)
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(len(payload["questions"]), 1)

            count = target.import_bank(bank_path)
            self.assertEqual(count, 1)
            imported = target.get_question(question.id)
            self.assertIsNotNone(imported)
            self.assertEqual(imported.prompt, question.prompt)
            self.assertEqual(target.get_stats(question.id).attempts, 0)

            source.close()
            target.close()

    def test_validate_rejects_duplicate_ids(self) -> None:
        question = Question(
            type=QuestionType.SINGLE,
            subject="Math",
            prompt="1 + 1 = ?",
            options=["1", "2"],
            correct_answers=[1],
        ).to_dict()
        payload = {"schema_version": 1, "questions": [question, json.loads(json.dumps(question))]}
        with self.assertRaises(ValueError):
            validate_bank_payload(payload)


if __name__ == "__main__":
    unittest.main()
