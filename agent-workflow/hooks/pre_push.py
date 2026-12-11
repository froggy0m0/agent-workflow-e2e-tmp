"""Pre-push entry point and validation result handling."""

import subprocess
import sys
from collections.abc import Callable

from canonical_review import review_problem
from cli_chatgpt import run_prompt
from push_range import PushRangeError, comparison_start


def validate_with_codex(base_sha: str, local_sha: str) -> str:
    prompt = f"""코드·캔버스·정본의 일치 여부를 읽기 전용으로 검증해.
비교 시작점 A: {base_sha}
이번 push 대상 커밋 C: {local_sha}

A와 C에 저장된 상태의 차이를 확인하고, 판단에 필요한 파일은 C에서 읽어.
작업 디렉터리의 미커밋 내용이나 현재 브랜치의 최신 상태는 검증에 사용하지 마.
관련 코드와 정본의 동작 기준이 맞는지, 적용 조건이 겹치는 정본 기준이 충돌하지 않는지 확인해.
이번 작업 캔버스에서 이후 작업에도 적용할 기준이 생기거나 바뀌었다면 정본 반영 여부를 확인하고,
정본에 근거가 연결되어 있다면 해당 근거가 현재 기준을 뒷받침하는지 확인해.
파일을 수정하거나 커밋하지 마.

답변 첫 줄은 PASS, MISMATCH, INCONCLUSIVE 중 하나만 정확히 출력해.
충분한 근거로 적용되는 항목을 모두 확인했으면 PASS, 불일치를 확인했으면 MISMATCH,
확인에 필요한 근거가 부족하면 INCONCLUSIVE야.
둘째 줄부터 사람이 읽을 설명을 적어. 문제가 있으면 위치, 근거, 다음에 수정하거나 확인할 내용을 알려줘.
판정 앞에는 인사말, 서식, 코드 블록을 붙이지 마.
"""
    return run_prompt(prompt, timeout=128)


def check_validation(
    run_validation: Callable[[str, str], str], base_sha: str, local_sha: str
) -> int:
    try:
        output = run_validation(base_sha, local_sha)
    except subprocess.TimeoutExpired:
        print("[pre-push] 내용 검증 시간 초과", file=sys.stderr)
        return 1
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"[pre-push] 검증 CLI 실행 실패: {error}", file=sys.stderr)
        return 1

    verdict, _, explanation = output.partition("\n")
    if verdict == "PASS":
        return 0
    if verdict == "MISMATCH":
        print("[pre-push] 내용 불일치", file=sys.stderr)
    elif verdict == "INCONCLUSIVE":
        print("[pre-push] 판단 불가", file=sys.stderr)
    else:
        print("[pre-push] 판정 형식 오류", file=sys.stderr)
        return 1
    if explanation:
        print(explanation, file=sys.stderr, end="" if explanation.endswith("\n") else "\n")
    return 1


def main(run_validation: Callable[[str, str], str] = validate_with_codex) -> int:
    target_tips: dict[str, str] = {}
    for update in sys.stdin:
        local_ref, local_sha, remote_ref, remote_sha = update.split()
        print(
            f"[pre-push] {local_ref} {local_sha} -> {remote_ref} {remote_sha}",
            file=sys.stderr,
        )
        if local_sha.strip("0"):
            try:
                base_sha = comparison_start(local_ref, local_sha, sys.argv[2], target_tips)
            except PushRangeError as error:
                print(f"[pre-push] {error}", file=sys.stderr)
                return 1
            try:
                problem = review_problem(base_sha, local_sha, remote_sha)
            except (OSError, subprocess.CalledProcessError) as error:
                print(f"[pre-push] 정본 검토 대상을 확인하지 못했습니다: {error}", file=sys.stderr)
                return 1
            if problem:
                print(f"[pre-push] {problem}", file=sys.stderr)
                return 1
            if check_validation(run_validation, base_sha, local_sha):
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
