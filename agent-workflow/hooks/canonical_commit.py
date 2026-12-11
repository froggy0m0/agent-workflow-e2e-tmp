"""Apply a read-only CLI's proposed canonical documents in a separate commit."""

import json
import subprocess
from pathlib import Path, PurePosixPath

from canonical_review import CANONICAL_PATH


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "--literal-pathspecs", *args])


def commit_proposal(source_sha: str, proposal: str) -> tuple[str, str]:
    data = json.loads(proposal)
    if not isinstance(data, dict):
        raise ValueError("정본 수정안은 JSON 객체여야 합니다.")
    reason = data.get("reason")
    files = data.get("files")
    if not isinstance(reason, str) or not reason.strip() or not isinstance(files, dict) or not files:
        raise ValueError("정본 수정안에 갱신 이유와 변경할 파일이 필요합니다.")

    previous: dict[str, bytes | None] = {}
    for name, content in files.items():
        relative = PurePosixPath(name)
        path = Path(name)
        if (
            not name.startswith(CANONICAL_PATH)
            or relative.as_posix() != name
            or ".." in relative.parts
            or ".git" in relative.parts
            or relative.suffix != ".md"
            or not isinstance(content, str)
            or not content.strip()
            or any(part.is_symlink() for part in (path, *path.parents))
        ):
            raise ValueError(f"정본 Markdown 파일만 수정할 수 있습니다: {name}")
        tracked = bool(git("ls-files", "--", name))
        if path.exists() and (not tracked or not path.is_file()):
            raise ValueError(f"정본 수정안과 충돌하는 로컬 파일이 있습니다: {name}")
        previous[name] = path.read_bytes() if path.exists() else None

    paths = list(files)
    if git("rev-parse", "HEAD").decode().strip() != source_sha:
        raise ValueError("검토 중에 현재 커밋이 바뀌어 정본을 갱신할 수 없습니다.")
    if git("status", "--porcelain", "-z", "--", *paths):
        raise ValueError("정본 수정 대상에 커밋하지 않은 변경이 있습니다.")

    written = []
    try:
        for name, content in files.items():
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            written.append(name)
            path.write_text(content, encoding="utf-8")
        git("add", "--", *paths)
        git(
            "commit", "--only", "-m", "정본 갱신",
            "-m", f"Source-Commit: {source_sha}", "--", *paths,
        )
    except (OSError, subprocess.CalledProcessError):
        if written and git("rev-parse", "HEAD").decode().strip() == source_sha:
            for name in written:
                path = Path(name)
                old_content = previous[name]
                if old_content is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(old_content)
            staged_paths = [
                name for name in written if git("diff", "--cached", "--name-only", "--", name)
            ]
            if staged_paths:
                git("add", "-A", "--", *staged_paths)
        raise

    canonical_sha = git("rev-parse", "HEAD").decode().strip()
    return canonical_sha, reason.strip()
