---
type: Canonical
title: 한국어 인사 문구 형식
description: 이름 입력값의 공백을 정리하고 빈 값이면 기본 호칭으로 인사 문구를 생성하는 기준을 정한다.
tags: [인사, 문자열, 포맷]
---

`greeting.py`의 `format_greeting(name: str) -> str`은 이름 문자열의 앞뒤 공백을 `strip()`으로 제거하고 `안녕하세요, {이름}님!` 형식의 문자열을 반환한다.

입력이 빈 문자열이거나 공백만 포함하면 기본 호칭 `손님`을 사용해 `안녕하세요, 손님님!`을 반환한다.

근거 · [작업 캔버스의 REASONS 1번 ‘빈 이름 입력 처리 기준’](../canvases/2026-12-12_greeting-format.md)
