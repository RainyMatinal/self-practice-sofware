from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import RAW_BANK_URL, local_bank_path
from .storage import Storage, validate_bank_payload


@dataclass(slots=True)
class SyncResult:
    ok: bool
    message: str


class SyncManager:
    def __init__(self, storage: Storage, repo_root: Path):
        self.storage = storage
        self.repo_root = repo_root
        self.bank_path = local_bank_path(repo_root)

    def export_json(self) -> SyncResult:
        payload = self.storage.export_bank(self.bank_path)
        count = len(payload["questions"])
        return SyncResult(True, f"已导出 {count} 道题到 {self.bank_path}")

    def save_and_push(self) -> SyncResult:
        self.storage.export_bank(self.bank_path)
        if not (self.repo_root / ".git").exists():
            return SyncResult(False, "本地已保存，但当前目录不是 Git 仓库，已跳过推送。")
        if not self._git_available():
            return SyncResult(False, "本地已保存，但没有找到 git 命令，已跳过推送。")

        rel_path = self.bank_path.relative_to(self.repo_root)
        status = self._run_git(["status", "--porcelain", str(rel_path)])
        if status.returncode != 0:
            return SyncResult(False, f"本地已保存，但读取 Git 状态失败：{status.stderr.strip()}")
        if not status.stdout.strip():
            return SyncResult(True, "本地已保存，题库 JSON 没有变化，无需推送。")

        add = self._run_git(["add", str(rel_path)])
        if add.returncode != 0:
            return SyncResult(False, f"本地已保存，但 Git add 失败：{add.stderr.strip()}")

        message = "Sync question bank"
        commit = self._run_git(["commit", "-m", message])
        if commit.returncode != 0:
            detail = commit.stderr.strip() or commit.stdout.strip()
            return SyncResult(False, f"本地已保存，但 Git commit 失败：{detail}")

        push = self._run_git(["push"])
        if push.returncode != 0:
            detail = push.stderr.strip() or push.stdout.strip()
            return SyncResult(False, f"本地已提交，但 Git push 失败：{detail}")
        return SyncResult(True, "本地已保存，并已推送到 GitHub。")

    def pull_public_bank(self, url: str = RAW_BANK_URL) -> SyncResult:
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                body = response.read()
        except urllib.error.URLError as exc:
            return SyncResult(False, f"下载题库失败：{exc}")
        try:
            payload = json.loads(body.decode("utf-8"))
            questions = validate_bank_payload(payload)
        except Exception as exc:
            return SyncResult(False, f"题库校验失败，本地数据未改变：{exc}")
        self.storage.import_bank_payload(payload)
        return SyncResult(True, f"已更新题库，共 {len(questions)} 道题。")

    def import_local_json(self) -> SyncResult:
        if not self.bank_path.exists():
            return SyncResult(False, f"没有找到题库文件：{self.bank_path}")
        try:
            count = self.storage.import_bank(self.bank_path)
        except Exception as exc:
            return SyncResult(False, f"导入失败，本地数据未改变：{exc}")
        return SyncResult(True, f"已从本地 JSON 导入 {count} 道题。")

    def _git_available(self) -> bool:
        result = subprocess.run(
            ["git", "--version"],
            cwd=self.repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode == 0

    def _run_git(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=self.repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
