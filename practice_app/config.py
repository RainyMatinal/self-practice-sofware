from __future__ import annotations

import os
from pathlib import Path


APP_NAME = "Self Practice"
APP_SLUG = "self_practice_software"
SCHEMA_VERSION = 1
DEFAULT_BRANCH = os.getenv("SELF_PRACTICE_BRANCH", "main")
GITHUB_OWNER = "RainyMatinal"
GITHUB_REPO = "self-practice-sofware"
REPO_SSH_URL = f"git@github.com:{GITHUB_OWNER}/{GITHUB_REPO}.git"
RAW_BANK_URL = (
    f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/"
    f"{DEFAULT_BRANCH}/data/question_bank.json"
)


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def app_data_dir() -> Path:
    override = os.getenv("SELF_PRACTICE_HOME")
    if override:
        return Path(override).expanduser().resolve()

    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / APP_SLUG

    return Path.home() / f".{APP_SLUG}"


def default_repo_root() -> Path:
    override = os.getenv("SELF_PRACTICE_REPO")
    if override:
        return Path(override).expanduser().resolve()

    root = project_root()
    if (root / ".git").exists():
        return root

    cwd = Path.cwd()
    if (cwd / ".git").exists():
        return cwd

    return root


def database_path() -> Path:
    data_dir = app_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "app.db"


def local_bank_path(repo_root: Path | None = None) -> Path:
    root = repo_root or default_repo_root()
    return root / "data" / "question_bank.json"
