from __future__ import annotations

import platform
import random
from typing import Any, Callable
from uuid import uuid4

import flet as ft

from .config import RAW_BANK_URL, database_path, default_repo_root
from .diffing import DiffSegment, reference_diff_segments
from .models import Question, QuestionStats, QuestionType, normalize_tags, utc_now_iso
from .storage import Storage
from .sync import SyncManager, SyncResult

BG = "#F5F5F7"
SURFACE = "#FFFFFF"
SOFT = "#F9FAFB"
TEXT = "#111827"
MUTED = "#6B7280"
LINE = "#E5E7EB"
BLUE = "#007AFF"
GREEN = "#34C759"
RED = "#FF3B30"
YELLOW = "#FFF4CC"



def pad(horizontal: int = 0, vertical: int = 0) -> ft.Padding:
    return ft.Padding(left=horizontal, top=vertical, right=horizontal, bottom=vertical)


def pad_only(left: int = 0, top: int = 0, right: int = 0, bottom: int = 0) -> ft.Padding:
    return ft.Padding(left=left, top=top, right=right, bottom=bottom)

def border_all(color: str, width: int = 1) -> ft.Border:
    side = ft.BorderSide(width, color)
    return ft.Border(left=side, top=side, right=side, bottom=side)


def border_bottom(color: str, width: int = 1) -> ft.Border:
    return ft.Border(bottom=ft.BorderSide(width, color))
def icon_name(name: str, fallback: str = "") -> str:
    icons = ft.Icons if hasattr(ft, "Icons") else getattr(ft, "icons", None)
    return str(getattr(icons, name, fallback)) if icons else fallback


class PracticeApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.storage = Storage(database_path())
        self.sync = SyncManager(self.storage, default_repo_root())
        self.authoring_enabled = platform.system().lower() == "windows"
        self.active_tab = "practice"
        self.practice_mode = "顺序"
        self.practice_pool: list[Question] = []
        self.current_index = 0
        self.selected_answers: set[int] = set()
        self.short_answer = ""
        self.feedback = ""
        self.feedback_ok: bool | None = None
        self.short_segments: list[DiffSegment] = []
        self.short_waiting_for_mark = False
        self.form = self.empty_form()
        self.status_message = "准备好了。"
        self.status_ok = True
        self.configure_page()
        self.seed_if_empty()
        self.refresh_practice_pool()
        self.render()

    def configure_page(self) -> None:
        self.page.title = "Self Practice"
        self.page.bgcolor = BG
        self.page.padding = 0
        self.page.spacing = 0
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.window_min_width = 390
        self.page.window_min_height = 720

    def seed_if_empty(self) -> None:
        if self.storage.list_questions():
            return
        samples = [
            Question(type=QuestionType.SINGLE, subject="示例", tags=["入门"], prompt="这是一道单选题示例：本软件的本地数据核心是什么？", options=["Excel", "SQLite", "浏览器缓存", "远程服务器"], correct_answers=[1], explanation="本软件采用本地优先架构，SQLite 是实际运行时的数据源。", source="系统示例"),
            Question(type=QuestionType.MULTIPLE, subject="示例", tags=["入门"], prompt="下面哪些字段会被保存到题库？", options=["完整题干", "科目", "标签", "章节难度"], correct_answers=[0, 1, 2], explanation="当前需求不需要章节和难度。", source="系统示例"),
            Question(type=QuestionType.SHORT, subject="示例", tags=["简答"], prompt="简述本软件的同步思路。", short_answer="本地使用 SQLite 保存题库和统计数据。电脑端导出规范 JSON 后推送到 GitHub。手机端只拉取公开 JSON，并在校验通过后导入本地数据库。", explanation="简答题不自动评分，只展示参考答案中缺少的句子。", source="系统示例"),
        ]
        for question in samples:
            self.storage.upsert_question(question)
        self.sync.export_json()

    def render(self) -> None:
        self.page.controls.clear()
        self.page.add(ft.Container(expand=True, bgcolor=BG, content=ft.Column(expand=True, spacing=0, controls=[self.header(), self.nav(), ft.Container(expand=True, padding=22, content=self.content())])))
        self.page.update()

    def header(self) -> ft.Control:
        mode = "电脑端编辑模式" if self.authoring_enabled else "手机端只读更新"
        return ft.Container(bgcolor=SURFACE, padding=pad_only(left=24, right=24, top=22, bottom=12), border=border_bottom(LINE), content=ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=[ft.Column(spacing=2, controls=[ft.Text("Self Practice", size=30, weight=ft.FontWeight.W_700, color=TEXT), ft.Text(f"{len(self.storage.list_questions())} 道题 · {mode}", size=13, color=MUTED)]), self.status_pill(self.status_message, self.status_ok)]))

    def nav(self) -> ft.Control:
        items = [("practice", "练习", "PLAY_ARROW_ROUNDED"), ("library", "题库", "LIBRARY_BOOKS_OUTLINED"), ("mistakes", "错题", "ERROR_OUTLINE"), ("stats", "统计", "BAR_CHART_ROUNDED"), ("sync", "同步", "SYNC_ROUNDED")]
        return ft.Container(bgcolor=SURFACE, padding=pad(18, 12), content=ft.Row(scroll=ft.ScrollMode.AUTO, spacing=10, controls=[self.nav_button(*item) for item in items]))

    def nav_button(self, key: str, label: str, icon: str) -> ft.Control:
        active = self.active_tab == key
        return ft.Container(border_radius=22, animate=ft.Animation(160, ft.AnimationCurve.EASE_OUT), padding=pad(14, 10), bgcolor=BLUE if active else SOFT, border=border_all(BLUE if active else LINE), on_click=lambda _: self.switch_tab(key), content=ft.Row(spacing=6, tight=True, controls=[ft.Icon(icon_name(icon), size=17, color=SURFACE if active else TEXT), ft.Text(label, size=14, weight=ft.FontWeight.W_600, color=SURFACE if active else TEXT)]))

    def switch_tab(self, key: str) -> None:
        self.active_tab = key
        if key == "practice" and not self.practice_pool:
            self.refresh_practice_pool()
        self.render()

    def content(self) -> ft.Control:
        return {"practice": self.practice_view, "library": self.library_view, "mistakes": self.mistakes_view, "stats": self.stats_view, "sync": self.sync_view}[self.active_tab]()

    def practice_view(self) -> ft.Control:
        if not self.practice_pool:
            return self.empty_state("还没有可练习的题目", "先在题库里添加题目，或从 GitHub 更新公开题库。", self.open_library)
        question = self.practice_pool[self.current_index % len(self.practice_pool)]
        stats = self.storage.get_stats(question.id)
        return ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=16, controls=[ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, controls=[ft.Row(spacing=10, controls=[self.mode_button("顺序"), self.mode_button("随机")]), ft.Text(f"{self.current_index + 1} / {len(self.practice_pool)}", color=MUTED, size=13)]), self.question_card(question, stats)])

    def mode_button(self, mode: str) -> ft.Control:
        active = self.practice_mode == mode
        return ft.Container(border_radius=18, padding=pad(14, 8), bgcolor=TEXT if active else SURFACE, border=border_all(TEXT if active else LINE), on_click=lambda _: self.set_practice_mode(mode), content=ft.Text(mode, size=13, weight=ft.FontWeight.W_600, color=SURFACE if active else TEXT))

    def set_practice_mode(self, mode: str) -> None:
        self.practice_mode = mode
        self.refresh_practice_pool()
        self.render()

    def refresh_practice_pool(self, source: list[Question] | None = None) -> None:
        questions = source or list(self.storage.list_questions())
        if self.practice_mode == "随机":
            questions = questions[:]
            random.shuffle(questions)
        else:
            questions = list(reversed(questions))
        self.practice_pool = questions
        self.current_index = 0
        self.reset_answer_state()

    def question_card(self, question: Question, stats: QuestionStats) -> ft.Control:
        controls: list[ft.Control] = [ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, controls=[ft.Row(spacing=8, controls=[self.chip(question.subject, BLUE, True), self.chip(self.type_label(question.type), GREEN, True)]), ft.Text(f"练习 {stats.attempts} 次 · 正确率 {stats.accuracy:.0%}", size=13, color=MUTED)]), ft.Text(question.prompt, size=22, weight=ft.FontWeight.W_600, color=TEXT, selectable=True), self.tag_row(question.tags)]
        if question.type == QuestionType.SINGLE:
            controls.append(self.single_controls(question))
        elif question.type == QuestionType.MULTIPLE:
            controls.append(self.multiple_controls(question))
        else:
            controls.append(self.short_controls())
        if self.feedback:
            controls.append(self.feedback_block(question))
        controls.append(ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, controls=[self.secondary_button("上一题", "ARROW_BACK_IOS_NEW_ROUNDED", self.previous_question), ft.Row(spacing=10, controls=[self.secondary_button("跳过", "SKIP_NEXT_ROUNDED", self.next_question), self.primary_button("提交", "CHECK_ROUNDED", self.submit_answer)])]))
        return self.panel(ft.Column(spacing=18, controls=controls))
    def single_controls(self, question: Question) -> ft.Control:
        value = str(next(iter(self.selected_answers), ""))
        return ft.RadioGroup(value=value, on_change=lambda e: self.set_single_answer(e.control.value), content=ft.Column(spacing=8, controls=[ft.Radio(value=str(i), label=f"{chr(65 + i)}. {text}") for i, text in enumerate(question.options)]))

    def multiple_controls(self, question: Question) -> ft.Control:
        return ft.Column(spacing=8, controls=[ft.Checkbox(label=f"{chr(65 + i)}. {text}", value=i in self.selected_answers, on_change=lambda e, idx=i: self.toggle_multiple_answer(idx, bool(e.control.value))) for i, text in enumerate(question.options)])

    def short_controls(self) -> ft.Control:
        controls: list[ft.Control] = [ft.TextField(value=self.short_answer, hint_text="写下你的答案", multiline=True, min_lines=5, max_lines=9, border_radius=16, border_color=LINE, focused_border_color=BLUE, bgcolor=SOFT, on_change=lambda e: setattr(self, "short_answer", e.control.value))]
        if self.short_waiting_for_mark:
            controls.append(ft.Row(spacing=10, wrap=True, controls=[self.primary_button("我答对了", "THUMB_UP_ALT_OUTLINED", lambda _: self.mark_short(True)), self.danger_button("需要复习", "REPLAY_ROUNDED", lambda _: self.mark_short(False))]))
        return ft.Column(spacing=12, controls=controls)

    def set_single_answer(self, value: str | None) -> None:
        self.selected_answers = {int(value)} if value not in (None, "") else set()

    def toggle_multiple_answer(self, index: int, selected: bool) -> None:
        if selected:
            self.selected_answers.add(index)
        else:
            self.selected_answers.discard(index)

    def submit_answer(self, _: Any = None) -> None:
        if not self.practice_pool:
            return
        question = self.practice_pool[self.current_index % len(self.practice_pool)]
        if question.type in {QuestionType.SINGLE, QuestionType.MULTIPLE}:
            if not self.selected_answers:
                self.set_status("请先选择答案。", False)
                return
            selected = sorted(self.selected_answers)
            correct = selected == question.correct_answers
            self.storage.record_attempt(question.id, correct, selected)
            answer_text = "、".join(chr(65 + i) for i in question.correct_answers)
            self.feedback_ok = correct
            self.feedback = "回答正确。" if correct else f"回答错误。正确答案：{answer_text}"
        else:
            if not self.short_answer.strip():
                self.set_status("请先填写简答内容。", False)
                return
            self.short_segments = reference_diff_segments(self.short_answer, question.short_answer)
            missing_count = sum(1 for segment in self.short_segments if segment.missing)
            self.feedback_ok = missing_count == 0
            self.feedback = "参考答案对比已生成，请自行判断本题是否掌握。"
            self.short_waiting_for_mark = True
        self.render()

    def mark_short(self, correct: bool) -> None:
        question = self.practice_pool[self.current_index % len(self.practice_pool)]
        self.storage.record_attempt(question.id, correct, self.short_answer)
        self.short_waiting_for_mark = False
        self.feedback_ok = correct
        self.feedback = "已记录为掌握。" if correct else "已加入错题本。"
        self.render()

    def feedback_block(self, question: Question) -> ft.Control:
        controls: list[ft.Control] = [ft.Container(border_radius=14, padding=14, bgcolor="#ECFDF3" if self.feedback_ok else "#FFF1F0", content=ft.Text(self.feedback, color=GREEN if self.feedback_ok else RED, size=14))]
        if question.type == QuestionType.SHORT and self.short_segments:
            controls.append(ft.Text("参考答案", size=16, weight=ft.FontWeight.W_600, color=TEXT))
            controls.append(ft.Column(spacing=8, controls=[self.diff_sentence(s.text, s.missing) for s in self.short_segments if s.text != "\n"]))
        if question.explanation.strip():
            controls.append(ft.Text("解析", size=16, weight=ft.FontWeight.W_600, color=TEXT))
            controls.append(ft.Text(question.explanation, size=14, color=MUTED, selectable=True))
        return ft.Column(spacing=10, controls=controls)

    def diff_sentence(self, text: str, missing: bool) -> ft.Control:
        return ft.Container(border_radius=12, padding=12, bgcolor=YELLOW if missing else SOFT, border=border_all("#F9D776" if missing else LINE), content=ft.Text(text, size=14, color=TEXT, selectable=True))

    def next_question(self, _: Any = None) -> None:
        if self.practice_pool:
            self.current_index = (self.current_index + 1) % len(self.practice_pool)
            self.reset_answer_state()
        self.render()

    def previous_question(self, _: Any = None) -> None:
        if self.practice_pool:
            self.current_index = (self.current_index - 1) % len(self.practice_pool)
            self.reset_answer_state()
        self.render()

    def reset_answer_state(self) -> None:
        self.selected_answers = set()
        self.short_answer = ""
        self.feedback = ""
        self.feedback_ok = None
        self.short_segments = []
        self.short_waiting_for_mark = False

    def library_view(self) -> ft.Control:
        rows = self.storage.list_questions(include_stats=True)
        controls: list[ft.Control] = [ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, controls=[ft.Column(spacing=2, controls=[ft.Text("题库", size=24, weight=ft.FontWeight.W_700, color=TEXT), ft.Text("电脑端新增和修改，保存后会立即尝试同步。", size=13, color=MUTED)]), self.primary_button("新建题目", "ADD_ROUNDED", self.new_form)])]
        if not self.authoring_enabled:
            controls.append(self.notice("手机端只拉取题库，不提供新增和修改入口。"))
        elif self.form["editing"]:
            controls.append(self.question_form())
        controls.extend(self.question_list_item(q, s) for q, s in rows) if rows else controls.append(self.notice("题库还没有题目。"))
        return ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=14, controls=controls)

    def question_list_item(self, question: Question, stats: QuestionStats) -> ft.Control:
        actions = [self.secondary_button("练习", "PLAY_ARROW_ROUNDED", lambda _, q=question: self.practice_single(q))]
        if self.authoring_enabled:
            actions += [self.secondary_button("编辑", "EDIT_OUTLINED", lambda _, q=question: self.edit_question(q)), self.danger_button("删除", "DELETE_OUTLINE", lambda _, q=question: self.delete_question(q))]
        return self.panel(ft.Column(spacing=10, controls=[ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, controls=[ft.Row(spacing=8, controls=[self.chip(question.subject, BLUE, True), self.chip(self.type_label(question.type), GREEN, True)]), ft.Text(f"{stats.attempts} 次 · {stats.accuracy:.0%}", size=13, color=MUTED)]), ft.Text(question.prompt, size=16, weight=ft.FontWeight.W_600, color=TEXT, max_lines=3), self.tag_row(question.tags), ft.Row(spacing=8, wrap=True, controls=actions)]))

    def question_form(self) -> ft.Control:
        state = self.form
        controls: list[ft.Control] = [ft.Text("编辑题目" if state["id"] else "新建题目", size=20, weight=ft.FontWeight.W_700, color=TEXT), ft.Dropdown(label="题型", value=state["type"], options=[ft.dropdown.Option(QuestionType.SINGLE.value, "单选题"), ft.dropdown.Option(QuestionType.MULTIPLE.value, "多选题"), ft.dropdown.Option(QuestionType.SHORT.value, "简答题")], border_radius=14, on_change=lambda e: self.change_question_type(e.control.value)), self.text_field("科目", state["subject"], lambda e: self.set_form_value("subject", e.control.value)), self.text_field("标签，用逗号分隔", state["tags"], lambda e: self.set_form_value("tags", e.control.value)), self.text_field("完整题干", state["prompt"], lambda e: self.set_form_value("prompt", e.control.value), multiline=True, min_lines=4)]
        if state["type"] in {QuestionType.SINGLE.value, QuestionType.MULTIPLE.value}:
            controls.append(ft.Text("选项", size=15, weight=ft.FontWeight.W_600, color=TEXT))
            for index, value in enumerate(state["options"]):
                controls.append(ft.Row(spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=[ft.Text(chr(65 + index), size=13, color=MUTED, width=22), self.text_field("选项内容", value, lambda e, idx=index: self.set_option(idx, e.control.value), expand=True), ft.IconButton(icon=icon_name("REMOVE_CIRCLE_OUTLINE"), tooltip="删除选项", on_click=lambda _, idx=index: self.remove_option(idx))]))
            controls.append(self.secondary_button("增加选项", "ADD_CIRCLE_OUTLINE", self.add_option))
        controls.append(ft.Text("正确答案", size=15, weight=ft.FontWeight.W_600, color=TEXT))
        controls.append(self.answer_editor())
        controls += [self.text_field("解析，可以为空", state["explanation"], lambda e: self.set_form_value("explanation", e.control.value), multiline=True, min_lines=2), self.text_field("来源", state["source"], lambda e: self.set_form_value("source", e.control.value)), ft.Row(spacing=10, wrap=True, controls=[self.primary_button("保存并同步", "SAVE_OUTLINED", self.save_question), self.secondary_button("取消", "CLOSE_ROUNDED", self.cancel_form)])]
        return self.panel(ft.Column(spacing=12, controls=controls))
    def answer_editor(self) -> ft.Control:
        state = self.form
        if state["type"] == QuestionType.SINGLE.value:
            value = str(next(iter(state["correct_answers"]), ""))
            return ft.RadioGroup(value=value, on_change=lambda e: self.set_form_single_answer(e.control.value), content=ft.Column(spacing=4, controls=[ft.Radio(value=str(i), label=f"{chr(65 + i)} 是正确答案") for i, _ in enumerate(state["options"])]))
        if state["type"] == QuestionType.MULTIPLE.value:
            return ft.Column(spacing=4, controls=[ft.Checkbox(label=f"{chr(65 + i)} 是正确答案", value=i in state["correct_answers"], on_change=lambda e, idx=i: self.toggle_form_answer(idx, bool(e.control.value))) for i, _ in enumerate(state["options"])])
        return self.text_field("参考答案", state["short_answer"], lambda e: self.set_form_value("short_answer", e.control.value), multiline=True, min_lines=4)

    def empty_form(self) -> dict[str, Any]:
        return {"editing": False, "id": "", "type": QuestionType.SINGLE.value, "subject": "", "tags": "", "prompt": "", "options": ["", ""], "correct_answers": set(), "short_answer": "", "explanation": "", "source": "", "created_at": ""}

    def new_form(self, _: Any = None) -> None:
        if not self.authoring_enabled:
            self.set_status("手机端只支持更新题库。", False)
            return
        self.form = self.empty_form()
        self.form["editing"] = True
        self.render()

    def edit_question(self, question: Question) -> None:
        self.form = {"editing": True, "id": question.id, "type": question.type.value, "subject": question.subject, "tags": ", ".join(question.tags), "prompt": question.prompt, "options": question.options[:] if question.options else ["", ""], "correct_answers": set(question.correct_answers), "short_answer": question.short_answer, "explanation": question.explanation, "source": question.source, "created_at": question.created_at}
        self.render()

    def set_form_value(self, key: str, value: str) -> None:
        self.form[key] = value

    def change_question_type(self, value: str) -> None:
        self.form["type"] = value
        self.form["correct_answers"] = set()
        if value in {QuestionType.SINGLE.value, QuestionType.MULTIPLE.value} and len(self.form["options"]) < 2:
            self.form["options"] = ["", ""]
        self.render()

    def set_option(self, index: int, value: str) -> None:
        self.form["options"][index] = value

    def add_option(self, _: Any = None) -> None:
        self.form["options"].append("")
        self.render()

    def remove_option(self, index: int) -> None:
        if len(self.form["options"]) <= 2:
            self.set_status("选择题至少保留两个选项。", False)
            return
        self.form["options"].pop(index)
        self.form["correct_answers"] = {item if item < index else item - 1 for item in self.form["correct_answers"] if item != index}
        self.render()

    def set_form_single_answer(self, value: str | None) -> None:
        self.form["correct_answers"] = {int(value)} if value not in (None, "") else set()

    def toggle_form_answer(self, index: int, selected: bool) -> None:
        if selected:
            self.form["correct_answers"].add(index)
        else:
            self.form["correct_answers"].discard(index)

    def save_question(self, _: Any = None) -> None:
        state = self.form
        try:
            question = Question(id=state["id"] or uuid4().hex, type=QuestionType(state["type"]), subject=state["subject"], tags=normalize_tags(state["tags"]), prompt=state["prompt"], options=state["options"], correct_answers=sorted(state["correct_answers"]), short_answer=state["short_answer"], explanation=state["explanation"], source=state["source"], created_at=state["created_at"] or utc_now_iso())
            question.validate()
        except Exception as exc:
            self.set_status(f"保存失败：{exc}", False)
            return
        self.storage.upsert_question(question)
        result = self.sync.save_and_push() if self.authoring_enabled else self.sync.export_json()
        self.form = self.empty_form()
        self.refresh_practice_pool()
        self.set_status_from_result(result)

    def cancel_form(self, _: Any = None) -> None:
        self.form = self.empty_form()
        self.render()

    def delete_question(self, question: Question) -> None:
        self.storage.delete_question(question.id)
        result = self.sync.save_and_push()
        self.refresh_practice_pool()
        self.set_status_from_result(result)

    def practice_single(self, question: Question) -> None:
        self.practice_pool = [question]
        self.current_index = 0
        self.reset_answer_state()
        self.active_tab = "practice"
        self.render()

    def open_library(self, _: Any = None) -> None:
        self.switch_tab("library")

    def mistakes_view(self) -> ft.Control:
        mistakes = self.storage.list_mistakes()
        controls: list[ft.Control] = [ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, controls=[ft.Column(spacing=2, controls=[ft.Text("错题本", size=24, weight=ft.FontWeight.W_700, color=TEXT), ft.Text("错题会自动加入，也可以随时手动清空。", size=13, color=MUTED)]), self.danger_button("清空错题本", "DELETE_SWEEP_OUTLINED", self.clear_mistakes)])]
        controls.extend(self.question_list_item(q, s) for q, s in mistakes) if mistakes else controls.append(self.notice("错题本是空的。"))
        return ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=14, controls=controls)

    def clear_mistakes(self, _: Any = None) -> None:
        self.storage.clear_mistakes()
        self.set_status("错题本已清空。", True)

    def stats_view(self) -> ft.Control:
        rows = self.storage.list_questions(include_stats=True)
        controls: list[ft.Control] = [ft.Text("统计", size=24, weight=ft.FontWeight.W_700, color=TEXT), ft.Text("统计每道题练习次数和准确率。", size=13, color=MUTED)]
        controls.extend(self.stats_item(q, s) for q, s in rows) if rows else controls.append(self.notice("暂无统计数据。"))
        return ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=14, controls=controls)

    def stats_item(self, question: Question, stats: QuestionStats) -> ft.Control:
        return self.panel(ft.Column(spacing=10, controls=[ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, controls=[ft.Text(question.prompt, size=15, weight=ft.FontWeight.W_600, color=TEXT, max_lines=2), ft.Text(f"{stats.accuracy:.0%}", size=22, weight=ft.FontWeight.W_700, color=BLUE)]), ft.ProgressBar(value=stats.accuracy, color=BLUE, bgcolor=LINE), ft.Text(f"练习 {stats.attempts} 次 · 正确 {stats.correct} 次 · 错误 {stats.wrong} 次", size=13, color=MUTED)]))

    def sync_view(self) -> ft.Control:
        return ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=14, controls=[ft.Text("同步", size=24, weight=ft.FontWeight.W_700, color=TEXT), ft.Text("本地优先。电脑端推送题库 JSON，手机端只从公开 GitHub 地址更新。", size=13, color=MUTED), self.panel(ft.Column(spacing=12, controls=[self.info_row("数据库", str(self.storage.db_path)), self.info_row("题库 JSON", str(self.sync.bank_path)), self.info_row("公开下载", RAW_BANK_URL)])), ft.Row(spacing=10, wrap=True, controls=[self.primary_button("导出 JSON", "UPLOAD_FILE_OUTLINED", self.export_json), self.primary_button("保存并推送", "CLOUD_UPLOAD_OUTLINED", self.push_json), self.secondary_button("导入本地 JSON", "FILE_DOWNLOAD_OUTLINED", self.import_local_json), self.secondary_button("从 GitHub 更新", "CLOUD_DOWNLOAD_OUTLINED", self.pull_github)]), self.notice("Release 历史版本建议通过 tag 触发 GitHub Actions 发布，仓库里已经准备好工作流。")])
    def export_json(self, _: Any = None) -> None:
        self.set_status_from_result(self.sync.export_json())

    def push_json(self, _: Any = None) -> None:
        self.set_status_from_result(self.sync.save_and_push())

    def import_local_json(self, _: Any = None) -> None:
        result = self.sync.import_local_json()
        if result.ok:
            self.refresh_practice_pool()
        self.set_status_from_result(result)

    def pull_github(self, _: Any = None) -> None:
        result = self.sync.pull_public_bank()
        if result.ok:
            self.refresh_practice_pool()
        self.set_status_from_result(result)

    def set_status_from_result(self, result: SyncResult) -> None:
        self.set_status(result.message, result.ok)

    def set_status(self, message: str, ok: bool) -> None:
        self.status_message = message
        self.status_ok = ok
        self.render()

    def panel(self, content: ft.Control) -> ft.Control:
        return ft.Container(bgcolor=SURFACE, border_radius=24, padding=20, border=border_all(LINE), animate=ft.Animation(180, ft.AnimationCurve.EASE_OUT), content=content)

    def primary_button(self, label: str, icon: str, handler: Callable[[Any], None]) -> ft.Control:
        return self.button(label, icon, handler, BLUE, SURFACE, BLUE)

    def secondary_button(self, label: str, icon: str, handler: Callable[[Any], None]) -> ft.Control:
        return self.button(label, icon, handler, SURFACE, TEXT, LINE)

    def danger_button(self, label: str, icon: str, handler: Callable[[Any], None]) -> ft.Control:
        return self.button(label, icon, handler, "#FFF1F0", RED, "#FFD1CE")

    def button(self, label: str, icon: str, handler: Callable[[Any], None], bgcolor: str, color: str, border: str) -> ft.Control:
        return ft.Container(border_radius=20, padding=pad(14, 10), bgcolor=bgcolor, border=border_all(border), animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT), on_click=handler, content=ft.Row(spacing=6, tight=True, controls=[ft.Icon(icon_name(icon), size=17, color=color), ft.Text(label, size=13, weight=ft.FontWeight.W_600, color=color)]))

    def text_field(self, label: str, value: str, on_change: Callable[[Any], None], multiline: bool = False, min_lines: int = 1, expand: bool = False) -> ft.Control:
        return ft.TextField(label=label, value=value, expand=expand, multiline=multiline, min_lines=min_lines, max_lines=8 if multiline else 1, border_radius=14, border_color=LINE, focused_border_color=BLUE, on_change=on_change)

    def status_pill(self, message: str, ok: bool) -> ft.Control:
        text = message if len(message) <= 28 else message[:27] + "..."
        return ft.Container(border_radius=18, padding=pad(12, 8), bgcolor="#ECFDF3" if ok else "#FFF1F0", content=ft.Text(text, size=12, color=GREEN if ok else RED))

    def chip(self, label: str, color: str, light: bool = False) -> ft.Control:
        bgcolor = "#EFF6FF" if light and color == BLUE else "#ECFDF3" if light else color
        return ft.Container(border_radius=14, padding=pad(10, 5), bgcolor=bgcolor, content=ft.Text(label or "未分类", size=12, weight=ft.FontWeight.W_600, color=color if light else SURFACE))

    def tag_row(self, tags: list[str]) -> ft.Control:
        if not tags:
            return ft.Text("无标签", size=12, color=MUTED)
        return ft.Row(spacing=6, wrap=True, controls=[self.chip(tag, "#5856D6") for tag in tags])

    def notice(self, text: str) -> ft.Control:
        return ft.Container(border_radius=18, padding=16, bgcolor=SOFT, border=border_all(LINE), content=ft.Text(text, size=14, color=MUTED))

    def empty_state(self, title: str, body: str, handler: Callable[[Any], None]) -> ft.Control:
        return ft.Container(expand=True, alignment=ft.alignment.center, content=self.panel(ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14, controls=[ft.Icon(icon_name("ADD_ROUNDED"), size=42, color=BLUE), ft.Text(title, size=22, weight=ft.FontWeight.W_700, color=TEXT), ft.Text(body, size=14, color=MUTED, text_align=ft.TextAlign.CENTER), self.primary_button("去题库", "ARROW_FORWARD_ROUNDED", handler)])))

    def info_row(self, label: str, value: str) -> ft.Control:
        return ft.Column(spacing=2, controls=[ft.Text(label, size=12, color=MUTED), ft.Text(value, size=13, color=TEXT, selectable=True)])

    @staticmethod
    def type_label(question_type: QuestionType) -> str:
        return {QuestionType.SINGLE: "单选题", QuestionType.MULTIPLE: "多选题", QuestionType.SHORT: "简答题"}[question_type]


def build_app(page: ft.Page) -> None:
    PracticeApp(page)


def main() -> None:
    ft.app(target=build_app)