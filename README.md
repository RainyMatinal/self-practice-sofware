# Self Practice Software

一个本地优先的刷题软件，使用 Python + Flet 构建，目标是同一套代码运行在 Windows 和 Android 上。

## 功能

- 支持单选题、多选题、简答题。
- 选择题支持可变选项数量。
- 多选题必须完全一致才得分，漏选或多选都不得分。
- 简答题不自动评分，提交后展示参考答案，并逐句高亮用户答案缺少的内容。
- 题目字段包含完整题干、正确答案、解析、科目、标签、来源、创建时间、更新时间。
- 本地使用 SQLite 保存题库、错题本和练习统计。
- 导出规范 JSON 到 `data/question_bank.json`，用于 GitHub 同步。
- 电脑端新增/修改题目，保存后立即尝试 `git add`、`git commit`、`git push`。
- 手机端只从公开 GitHub 地址拉取题库 JSON，校验失败不会覆盖本地数据。
- 支持顺序练习、随机练习、错题本手动清空、每题练习次数和准确率统计。

## 数据路径

默认数据库位置：

- Windows: `%LOCALAPPDATA%/self_practice_software/app.db`
- 其他平台: `~/.self_practice_software/app.db`

题库同步文件：

```text
data/question_bank.json
```

可以用环境变量覆盖：

```text
SELF_PRACTICE_HOME=本地数据目录
SELF_PRACTICE_REPO=Git 仓库目录
SELF_PRACTICE_BRANCH=main
```

## 开发运行

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m practice_app
```

## Windows 打包

```bash
pip install -e ".[dev]"
flet build windows
```

Windows 打包通常需要安装 Visual Studio C++ 构建工具。

## Android 打包

```bash
pip install -e ".[dev]"
flet build apk
```

Flet 会按需处理 Android 构建依赖。首次构建时间会比较长。

## GitHub 同步

仓库地址：

```text
git@github.com:RainyMatinal/self-practice-sofware.git
```

电脑端保存题目时，应用会先写入 SQLite，再导出 `data/question_bank.json`，最后尝试提交并推送。Git 推送失败时，本地保存仍然成功。

手机端通过公开 raw 地址下载 `data/question_bank.json`，并先做 schema 和题目字段校验。校验通过才会导入 SQLite。

## 发布题库历史版本

每次保存都会形成普通 Git 历史。需要发布可下载的题库历史版本时，创建 tag：

```bash
git tag question-bank-v2026.07.02
git push origin question-bank-v2026.07.02
```

`.github/workflows/release-question-bank.yml` 会把当时的 `data/question_bank.json` 发布到 GitHub Release。

## 测试

```bash
python -m unittest
```
