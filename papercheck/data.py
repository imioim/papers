"""결과 파일과 코딩표를 읽어 대조 기준을 만든다.

기준(어떤 사업을 '상업 규모 성립'으로 볼지 등)은 설정 파일에 저자가 적는다.
도구는 그 기준대로 세기만 하고 기준을 스스로 정하지 않는다.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

DECIMAL = re.compile(r"(?<![\d.])(\d\.\d{3})(?![\d])")


def load_cases(cfg: dict, base: Path) -> pd.DataFrame:
    c = cfg["cases"]
    df = pd.read_csv(base / c["csv"], encoding="utf-8-sig")
    j = c.get("join")
    if j:
        x = pd.read_excel(base / j["xlsx"], sheet_name=j.get("sheet", 0))
        x = x[[j["right_on"], *j["columns"].keys()]].rename(columns=j["columns"])
        x[j["right_on"]] = pd.to_numeric(x[j["right_on"]], errors="coerce")
        df = df.merge(x, how="left", left_on=j["left_on"], right_on=j["right_on"])
    if c.get("filter"):
        df = df.query(c["filter"], engine="python")
    return df.reset_index(drop=True)


def result_numbers(paths: list[Path]) -> dict[str, list[str]]:
    """결과 파일에 나오는 소수 셋째 자리 수치 → 처음 나오는 줄(최대 3개)."""
    found: dict[str, list[str]] = {}
    for p in paths:
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for m in DECIMAL.finditer(line):
                v = m.group(1)
                lst = found.setdefault(v, [])
                if len(lst) < 3:
                    lst.append(f"{p.name}:{i}")
    return found


def result_header(paths: list[Path]) -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="replace")[:2000] for p in paths)
