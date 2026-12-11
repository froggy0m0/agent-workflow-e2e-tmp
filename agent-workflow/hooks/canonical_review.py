"""Store and check the canonical review result for a source commit."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from review_lock import open_review_lock, wait_for_review

CANVAS_PATH = "agent-workflow/knowledge/canvases/"
CANONICAL_PATH = "agent-workflow/knowledge/canonical/"


def needs_review(commit_sha: str) -> bool:
    paths = subprocess.check_output(
        [
            "git", "diff-tree", "--root", "-m", "--no-commit-id",
            "--name-only", "-r", "-z", commit_sha,
        ]
    ).decode(errors="surrogateescape").split("\0")
    return any(
        path
        and not path.startswith(CANONICAL_PATH)
        and (path.startswith(CANVAS_PATH) or not path.lower().endswith(".md"))
        for path in paths
    )


def result_path(commit_sha: str) -> Path:
    path = subprocess.check_output(
        ["git", "rev-parse", "--git-path", f"agent-workflow/canonical-update/{commit_sha}.json"],
        text=True,
    ).strip()
    return Path(path)


def save_result(
    commit_sha: str, status: str, reason: str, *, canonical_sha: str | None = None
) -> None:
    path = result_path(commit_sha)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary_path = Path(file.name)
        try:
            result = {"status": status, "reason": reason}
            if canonical_sha is not None:
                result["canonical_sha"] = canonical_sha
            json.dump(result, file, ensure_ascii=False)
            file.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def review_problem(base_sha: str, local_sha: str, remote_sha: str) -> str | None:
    args = ["git", "rev-list", local_sha, f"^{base_sha}"]
    if remote_sha.strip("0"):
        args.append(f"^{remote_sha}")
    commits = subprocess.check_output(args, text=True).splitlines()
    for commit_sha in commits:
        if not needs_review(commit_sha):
            continue
        path = result_path(commit_sha)
        retry_instruction = (
            f"원인을 확인한 뒤 python3 agent-workflow/hooks/post_commit.py --retry {commit_sha}"
            "를 실행하고 다시 push하세요."
        )
        with open_review_lock(path) as lock:
            if not wait_for_review(lock, commit_sha):
                return (
                    f"{commit_sha}: 정본 갱신 대기 시간이 지났습니다. "
                    "갱신이 끝난 뒤 git push를 다시 실행하세요."
                )
            try:
                result = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return f"{commit_sha}: 정본 검토 결과를 확인할 수 없습니다. {retry_instruction}"
        if not isinstance(result, dict):
            return f"{commit_sha}: 정본 검토 결과 형식이 잘못되었습니다."
        status, reason = result.get("status"), result.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            return f"{commit_sha}: 정본 검토 이유가 기록되지 않았습니다."
        if status == "update_required":
            return f"{commit_sha}: 정본 갱신이 아직 필요합니다. {reason}"
        if status == "failed":
            return f"{commit_sha}: 정본 검토에 실패했습니다. {reason} {retry_instruction}"
        if status == "updated":
            canonical_sha = result.get("canonical_sha")
            if not isinstance(canonical_sha, str) or len(canonical_sha) != len(commit_sha) or any(
                digit not in "0123456789abcdef" for digit in canonical_sha
            ):
                return f"{commit_sha}: 정본 커밋 SHA가 기록되지 않았습니다."
            included = subprocess.run(
                ["git", "merge-base", "--is-ancestor", canonical_sha, local_sha],
                capture_output=True,
            )
            if included.returncode:
                return (
                    f"{commit_sha}: 정본 커밋 {canonical_sha}가 이번 push에 포함되지 않았습니다. "
                    "정본 커밋을 포함해 git push를 다시 실행하세요."
                )
            print(f"[pre-push] {commit_sha}: 정본 갱신 커밋을 확인했습니다.", file=sys.stderr)
            continue
        if status != "no_update":
            return f"{commit_sha}: 정본 검토 상태를 확인할 수 없습니다."
        print(f"[pre-push] {commit_sha}: 정본 갱신이 불필요해 내용 검증을 이어갑니다.", file=sys.stderr)
    return None
