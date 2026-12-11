"""Korean farewell formatting rule for live agent-workflow E2E verification."""


def format_farewell(name: str, hour: int = 12) -> str:
    """Format a Korean farewell message.

    Business rule:
    - Strip whitespace from name; if empty, fall back to "손님".
    - Between 22:00 and 04:59 (hour >= 22 or hour < 5), use "안녕히 주무세요".
    - Otherwise, use "안녕히 가세요".
    """
    cleaned = name.strip() or "손님"
    closing = "안녕히 주무세요" if (hour >= 22 or hour < 5) else "안녕히 가세요"
    return f"{cleaned}님, {closing}!"
