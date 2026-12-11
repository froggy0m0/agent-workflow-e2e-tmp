"""Run prompts through the Codex CLI."""

import subprocess


def run_prompt(prompt: str, *, timeout: float | None = None) -> str:
    result = subprocess.run(
        [
            "codex", "-a", "never", "exec",
            "--sandbox", "read-only", "--ephemeral", "--color", "never", "-",
        ],
        input=prompt,
        text=True,
        stdout=subprocess.PIPE,
        timeout=timeout,
        check=True,
    )
    return result.stdout
