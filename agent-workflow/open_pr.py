"""Find or create a GitHub PR after a successful push."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

# Hook modules also run directly from this directory when invoked by Git.
sys.path.insert(0, str(Path(__file__).resolve().parent / "hooks"))
from canonical_review import result_path
from cli_chatgpt import run_prompt


def gh_api(endpoint: str, *args: str, payload: dict | None = None) -> object:
    method = "GET" if payload is None else "POST"
    return json.loads(subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", "--method", method, endpoint, *args],
        input=None if payload is None else json.dumps(payload),
        text=True, stderr=subprocess.PIPE, timeout=30,
    ))


def create_pr(repository: str, branch: str, target: str, commit: str) -> str:
    endpoint = f"repos/{repository}"
    work_ref = f"{endpoint}/git/ref/heads/{quote(branch, safe='/')}"
    target_ref = f"{endpoint}/git/ref/heads/{quote(target, safe='/')}"
    if gh_api(work_ref)["object"]["sha"] != commit:
        raise ValueError("원격 작업 브랜치가 지정한 커밋을 가리키지 않습니다.")
    target_commit = gh_api(target_ref)["object"]["sha"]
    if not isinstance(target_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", target_commit):
        raise ValueError("원격 대상 브랜치의 커밋 SHA가 올바르지 않습니다.")
    base = subprocess.check_output(
        ["git", "merge-base", "--", target_commit, commit], text=True,
    ).strip()
    commits = subprocess.check_output(["git", "rev-list", f"{base}..{commit}"], text=True)
    reasons = []
    for sha in commits.splitlines():
        path = result_path(sha)
        if path.is_file():
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("status") == "no_update":
                reasons.append(f"- `{sha[:12]}` {record['reason']}")

    draft = json.loads(run_prompt(
        f"두 Git 커밋 {base}와 {commit}의 차이 및 커밋에 저장된 작업 캔버스를 "
        "읽어 PR 제목과 Markdown 본문 초안을 작성해. 커밋되지 않은 수정은 사용하지 마. "
        "어떤 파일도 수정하거나 PR을 열지 마. title과 body 문자열이 있는 JSON 객체만 출력해.",
        timeout=128,
    ))
    title, body = draft["title"], draft["body"]
    if not isinstance(title, str) or not title.strip() or not isinstance(body, str) or not body.strip():
        raise ValueError("AI CLI 초안에 제목과 본문이 모두 필요합니다.")
    if reasons:
        body = body.rstrip() + "\n\n## 정본 갱신이 불필요했던 이유\n\n" + "\n".join(reasons)
    if gh_api(work_ref)["object"]["sha"] != commit:
        raise ValueError("초안 작성 중 원격 작업 브랜치의 커밋이 바뀌었습니다.")
    pr = gh_api(f"{endpoint}/pulls", "--input", "-", payload={
        "head": branch, "base": target, "title": title, "body": body, "draft": False,
    })
    return pr["html_url"]


def check_pr(repository: str, branch: str, target: str, *, commit: str | None = None) -> int:
    owner = repository.split("/", 1)[0]
    try:
        pulls = gh_api(
            f"repos/{repository}/pulls", "-f", "state=open",
            "-f", f"head={owner}:{branch}", "-F", "per_page=2",
        )
        if not isinstance(pulls, list):
            raise ValueError("expected a list")
        matches = [
            (pr["base"]["ref"], pr["html_url"])
            for pr in pulls
            if pr["head"]["repo"]["full_name"].casefold() == repository.casefold()
            and pr["head"]["ref"] == branch
        ]
        if any(not isinstance(base, str) or not isinstance(url, str) for base, url in matches):
            raise ValueError("expected PR target and URL")
    except subprocess.CalledProcessError as error:
        print(f"[PR] 조회 실패 ({branch}): {error.stderr.strip() or error.returncode}", file=sys.stderr)
        return 1
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"[PR] 조회 결과를 확인할 수 없습니다 ({branch}): {error}", file=sys.stderr)
        return 1

    if len(matches) != len(pulls) or len(matches) > 1:
        print(f"[PR] 열린 PR을 하나로 확정할 수 없습니다 ({branch}).", file=sys.stderr)
        return 1
    if not matches:
        if commit is None:
            print(f"[PR] 열린 PR이 없습니다 ({branch}).")
            return 0
        try:
            url = create_pr(repository, branch, target, commit)
        except subprocess.CalledProcessError as error:
            print(f"[PR] 생성 실패 ({branch}): {(error.stderr or '').strip() or error}", file=sys.stderr)
            return 1
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"[PR] 생성 실패 ({branch}): {error}", file=sys.stderr)
            return 1
        print(f"[PR] 신규 PR: {url}")
        return 0

    base, url = matches[0]
    if base != target:
        print(f"[PR] 대상 불일치 ({branch}): 검증 대상 '{target}', 기존 PR 대상 '{base}'. {url}", file=sys.stderr)
        return 1

    print(f"[PR] 기존 PR: {url}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="GitHub repository as OWNER/REPO")
    parser.add_argument("--branch", required=True, help="Pushed branch in that repository")
    parser.add_argument("--target", required=True, help="Target branch used by pre-push")
    parser.add_argument("--commit", help="Verified pushed commit SHA. Omit to only check for an open PR.")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", args.repo) or args.repo.endswith(("/.", "/..")):
        parser.error("--repo must be OWNER/REPO")
    if args.commit and not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", args.commit):
        parser.error("--commit must be a full commit SHA")
    return check_pr(args.repo, args.branch, args.target, commit=args.commit)


if __name__ == "__main__":
    sys.exit(main())
