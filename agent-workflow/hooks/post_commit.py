"""Review a new commit and apply a canonical proposal when needed."""

import argparse
import fcntl
import json
import subprocess
import sys
from collections.abc import Callable

from canonical_commit import commit_proposal
from canonical_review import needs_review, result_path, save_result
from cli_chatgpt import run_prompt
from review_lock import open_review_lock, try_lock

REVIEW_TIMEOUT_SECONDS = 128


def review_commit(
    commit_sha: str,
    *,
    source_label: str = "post-commit",
    run_cli: Callable[..., str] = run_prompt,
    timeout: float = REVIEW_TIMEOUT_SECONDS,
) -> int:
    prompt = (
        f"커밋 {commit_sha}에 저장된 변경과 해당 커밋의 캔버스·정본을 읽어 "
        "정본 갱신이 필요한지 검토해. 변경 근거는 지정된 커밋에서 읽어. "
        "파일을 수정하거나 커밋하지 마. 첫 줄에는 NO_UPDATE, UPDATE_NEEDED, INCONCLUSIVE 중 하나만 적어. "
        "NO_UPDATE 또는 INCONCLUSIVE라면 둘째 줄부터 판단 이유를 적어. "
        "UPDATE_NEEDED라면 나머지 출력은 코드 블록 없이 JSON 객체 하나만 적어. "
        '형식은 {"reason": "갱신 이유", "files": {"저장소 기준 파일 경로": "수정 후 파일 전체 내용"}}이야. '
        "files에는 agent-workflow/knowledge/canonical/ 아래에서 추가하거나 수정할 Markdown 파일만 넣어."
    )
    try:
        report = run_cli(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        reason = f"정본 검토 CLI 실행 제한 시간({int(timeout)}초)을 초과했습니다."
        save_result(commit_sha, "failed", reason)
        print(f"[{source_label}] {reason}", file=sys.stderr)
        return 1
    except (OSError, subprocess.CalledProcessError) as error:
        save_result(commit_sha, "failed", str(error))
        print(f"[{source_label}] Codex CLI 검토 실패: {error}", file=sys.stderr)
        return 1
    verdict, _, explanation = report.partition("\n")
    reason = explanation.strip()
    canonical_sha = None
    if verdict == "NO_UPDATE" and reason:
        status = "no_update"
    elif verdict == "UPDATE_NEEDED" and reason:
        try:
            canonical_sha, reason = commit_proposal(commit_sha, reason)
            status = "updated"
        except (ValueError, OSError, subprocess.CalledProcessError) as error:
            status = "failed"
            reason = f"정본 커밋을 만들지 못했습니다. {error}"
    else:
        status = "failed"
        if verdict != "INCONCLUSIVE" or not reason:
            reason = "Codex CLI가 유효한 정본 검토 판정과 이유를 반환하지 않았습니다."
    save_result(commit_sha, status, reason, canonical_sha=canonical_sha)
    print(f"[{source_label}] 정본 검토 결과 ({status}): {reason}", file=sys.stderr)
    return int(status == "failed")


def process_commit(
    commit_sha: str,
    *,
    retry: bool = False,
    skip_completed: bool = False,
    source_label: str = "post-commit",
    run_cli: Callable[..., str] = run_prompt,
    timeout: float = REVIEW_TIMEOUT_SECONDS,
) -> int:
    label = "재시도 대상" if retry else ("새 병합 커밋" if source_label == "post-merge" else "새 커밋")
    print(f"[{source_label}] {label}: {commit_sha}", file=sys.stderr)
    if not needs_review(commit_sha):
        return 0

    path = result_path(commit_sha)
    with open_review_lock(path) as lock:
        if not try_lock(lock, fcntl.LOCK_EX):
            print(f"[{source_label}] 이 커밋의 정본 검토가 이미 진행 중입니다.", file=sys.stderr)
            return 1
        if retry or skip_completed:
            try:
                previous = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                previous = None
            if isinstance(previous, dict) and previous.get("status") in ("updated", "no_update"):
                print(f"[{source_label}] 이 커밋의 정본 검토가 이미 완료됐습니다.", file=sys.stderr)
                return 0
        return review_commit(commit_sha, source_label=source_label, run_cli=run_cli, timeout=timeout)


def main(
    argv: list[str] | None = None,
    *,
    run_cli: Callable[..., str] = run_prompt,
    timeout: float = REVIEW_TIMEOUT_SECONDS,
) -> int:
    parser = argparse.ArgumentParser(description="정본 갱신을 검토한다.")
    parser.add_argument("--retry", metavar="SHA", help="기존 커밋의 정본 갱신 검토를 다시 실행한다.")
    retry = parser.parse_args(argv).retry
    commit_sha = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", f"{retry or 'HEAD'}^{{commit}}"],
        text=True,
    ).strip()
    if retry and subprocess.run(
        ["git", "merge-base", "--is-ancestor", commit_sha, "HEAD"]
    ).returncode:
        print("[post-commit] 현재 브랜치 이력에 없는 커밋입니다.", file=sys.stderr)
        return 1

    return process_commit(
        commit_sha,
        retry=bool(retry),
        source_label="post-commit",
        run_cli=run_cli,
        timeout=timeout,
    )


if __name__ == "__main__":
    raise SystemExit(main())
