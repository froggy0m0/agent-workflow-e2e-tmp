---
type: Canonical
title: 한국어 작별 문구 형식
description: 이름 처리와 시간대에 따른 한국어 작별 문구의 출력 기준을 정한다.
---

`farewell.py`의 `format_farewell(name: str, hour: int = 12) -> str`은 이름 앞뒤 공백을 `strip()`으로 제거하고 `{이름}님, {작별 문구}!` 형식의 문자열을 반환한다. 이름이 비어 있거나 공백만 포함하면 `손님`을 사용하므로 출력은 `손님님, {작별 문구}!`가 된다. 이름 처리 요구사항은 [작업 캔버스](../canvases/2026-12-12_farewell-rule.md)의 ‘요구사항과 작업 범위’에 있으며, 문장 형식은 구현을 따른다.

`hour >= 22` 또는 `hour < 5`인 경우(22:00~04:59) `안녕히 주무세요`를 사용한다. 그 외 시간에는 `안녕히 가세요`를 사용한다. [작업 캔버스의 REASONS 1번 ‘야간 작별 문구 기준 시간’](../canvases/2026-12-12_farewell-rule.md#reasons)
