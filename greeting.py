"""Simple Korean greeting formatter for E2E rehearsal."""


def format_greeting(name: str) -> str:
    cleaned = name.strip()
    target = cleaned if cleaned else "손님"
    return f"안녕하세요, {target}님!"
