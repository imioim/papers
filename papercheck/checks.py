"""원고 문장을 결과 파일·코딩표·다른 판과 대조한다.

모든 검사는 불일치를 보고만 하고 원고 문장을 고치지 않는다.
판정(어느 쪽이 맞는지, 어떻게 고칠지)은 저자가 한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from .data import DECIMAL
from .extract import Sentence

NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "single": 1, "both": 2,
}
KO_NUM = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}


@dataclass
class Finding:
    check: str            # 검사 종류
    verdict: str          # 불일치 / 확인 불가 / 일치
    doc: str
    loc: str
    sentence: str
    claim: str            # 원고가 말한 것
    data: str             # 자료가 보여 주는 것
    note: str = ""


def to_int(tok: str) -> int | None:
    tok = tok.strip().lower()
    if tok.isdigit():
        return int(tok)
    return NUM_WORDS.get(tok) or KO_NUM.get(tok)


def fuzzy(alias: str) -> re.Pattern:
    """공백 위치가 달라도 맞도록 글자 사이에 \\s*를 둔다. 're:'로 시작하면 정규식 그대로."""
    if alias.startswith("re:"):
        return re.compile(alias[3:], re.I)
    chars = [re.escape(c) for c in alias if not c.isspace()]
    return re.compile(r"\s*".join(chars), re.I)


# ------------------------------------------------------------------ 1. 소수 수치

def check_decimals(sents: list[Sentence], found: dict[str, list[str]], verified: dict) -> list[Finding]:
    out = []
    for s in sents:
        for m in DECIMAL.finditer(s.text):
            v = m.group(1)
            if v in found or s.text[m.end():m.end() + 1] == "%":
                continue
            if str(v) in verified:
                out.append(Finding("소수 수치", "일치", s.doc, s.loc, s.text, v,
                                   f"결과 파일에 없음, 저자 확인값: {verified[str(v)]}"))
                continue
            out.append(Finding("소수 수치", "확인 불가", s.doc, s.loc, s.text, v,
                               "결과 파일에 없는 값"))
    return out


# ------------------------------------------------------------------ 2. 프로그램 버전

VERSION_PATTERNS = {
    "R": re.compile(r"\bR\s*(?:version\s*|버전\s*)?(\d+\.\d+\.\d+)"),
    "QCA": re.compile(r"\bQCA\b[^\d\n]{0,25}?(\d+\.\d+(?:[.-]\d+)?)"),
}


def check_versions(sents: list[Sentence], header: str) -> list[Finding]:
    out = []
    for s in sents:
        for name, pat in VERSION_PATTERNS.items():
            for m in pat.finditer(s.text):
                v = m.group(1)
                around = s.text[max(0, m.start() - 4): m.end() + 6]
                if re.search(r">=|≥|이상|or later|or higher", around):
                    continue
                hdr = re.search(rf"{name}\s*(?:버전|version)\s*[:=]?\s*(\d+\.\d+(?:[.-]\d+)?)", header)
                if not hdr:
                    out.append(Finding("프로그램 버전", "확인 불가", s.doc, s.loc, s.text, f"{name} {v}",
                                       f"결과 파일 머리에 {name} 버전 기록 없음"))
                elif hdr.group(1) != v:
                    out.append(Finding("프로그램 버전", "불일치", s.doc, s.loc, s.text, f"{name} {v}",
                                       f"결과 파일: {name} {hdr.group(1)}"))
    return out


# ------------------------------------------------------------------ 3. 미확인 표시

UNCONFIRMED = re.compile(r"확인\s*예정|확인\s*필요|판정\s*필요|추후\s*확인|\bTBD\b|\bTODO\b|\[\?\]|\?\?")


def check_unconfirmed(sents: list[Sentence]) -> list[Finding]:
    return [Finding("미확인 표시", "불일치", s.doc, s.loc, s.text, m.group(0), "원고에 남은 미확인 표시")
            for s in sents for m in [UNCONFIRMED.search(s.text)] if m]


# ------------------------------------------------------------------ 4. 건수

def check_counts(sents: list[Sentence], df: pd.DataFrame, rules: list[dict]) -> list[Finding]:
    out = []
    for r in rules:
        expected = len(df.query(r["query"], engine="python"))
        pats = [re.compile(p, re.I) for p in r["patterns"]]
        ctx = re.compile(r["context"]) if r.get("context") else None
        for s in sents:
            if ctx and not ctx.search(s.text):
                continue
            for p in pats:
                for m in p.finditer(s.text):
                    n = to_int(m.group("n"))
                    if n is None:
                        continue
                    verdict = "일치" if n == expected else "불일치"
                    out.append(Finding("건수", verdict, s.doc, s.loc, s.text,
                                       f"{r['label']} {n}건", f"자료: {expected}건 ({r['query']})"))
    return out


# ------------------------------------------------------------------ 5. 집합 주장 ("10건은 모두 …")

SCOPE_BREAK = re.compile(
    r"그\s*가운데|이\s*가운데|그\s*중|으나|지만|으며|[가-힣]고,|었고|다만|반면|, (?:but|yet|while|whereas)\b|\bbut\b|\byet\b|"
    r"\bamong them\b|\bof which\b|\bof these\b|;", re.I)
UNIVERSAL = re.compile(r"모두|전부|모든|\ball\b|\beach\b|\bevery\b", re.I)
NEGATIVE = re.compile(r"없|않|\bno\b|\bwithout\b|\black", re.I)
MW_KO = re.compile(r"(\d[\d,]*)\s*MW\s*(미만|이하|초과|이상|를\s*넘|을\s*넘)")
MW_EN = re.compile(r"(under|below|less than|at most|up to|not exceeding|above|over|more than|exceeding)\s+(\d[\d,]*)\s*MW", re.I)
OPS = {"미만": "<", "이하": "<=", "초과": ">", "이상": ">=", "를넘": ">", "을넘": ">",
       "under": "<", "below": "<", "less than": "<", "at most": "<=", "up to": "<=", "not exceeding": "<=",
       "above": ">", "over": ">", "more than": ">", "exceeding": ">"}


def _cmp(a: float, op: str, b: float) -> bool:
    return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


def check_set_claims(sents: list[Sentence], df: pd.DataFrame, cfg: dict) -> list[Finding]:
    out = []
    conds = {k: [fuzzy(a) for a in v] for k, v in cfg.get("conditions", {}).items()}
    all_conds = [fuzzy(a) for a in cfg.get("all_conditions_aliases", [])]
    cap = cfg.get("capacity_column")
    name_col = cfg.get("name_column", "case")
    for set_id, sd in cfg.get("sets", {}).items():
        members = df.query(sd["query"], engine="python")
        aliases = [fuzzy(a) for a in sd["aliases"]]
        for s in sents:
            for ap in aliases:
                m = ap.search(s.text)
                if not m:
                    continue
                label = sd.get("label", set_id)
                # (a) 건수
                nums = re.findall(r"\d+|" + "|".join(NUM_WORDS), m.group(0), re.I)
                if nums:
                    n = to_int(nums[0])
                    if n is not None and n != len(members):
                        out.append(Finding("집합 건수", "불일치", s.doc, s.loc, s.text, m.group(0),
                                           f"자료: {label} {len(members)}건"))
                # (b) 범위: 별칭 앞 25자 + 별칭 뒤 첫 구분어까지
                tail = s.text[m.end():]
                br = SCOPE_BREAK.search(tail)
                scope = tail[: br.start()] if br else tail
                window = s.text[max(0, m.start() - 25): m.start()] + " " + scope
                if not UNIVERSAL.search(window):
                    break
                negative = bool(NEGATIVE.search(scope))
                mentioned = [k for k, pats in conds.items() if any(p.search(scope) for p in pats)]
                if any(p.search(scope) for p in all_conds):
                    mentioned = list(conds)
                cut = cfg.get("membership_cut", 0.5)
                for k in mentioned:
                    if negative:
                        bad = members[members[k] >= cut]
                        claim = f"{label} 모두 {k} 없음 (소속값 < {cut})"
                    else:
                        bad = members[members[k] <= cut]
                        claim = f"{label} 모두 {k} 갖춤 (소속값 > {cut})"
                    if len(bad):
                        lst = "; ".join(f"{r[name_col]} ({k}={r[k]:g})" for _, r in bad.iterrows())
                        out.append(Finding("집합 주장", "불일치", s.doc, s.loc, s.text, claim,
                                           f"{len(bad)}/{len(members)}건이 다름: {lst}"))
                    else:
                        out.append(Finding("집합 주장", "일치", s.doc, s.loc, s.text, claim,
                                           f"{len(members)}건 모두 해당"))
                if cap:
                    for mm in list(MW_KO.finditer(scope)) + list(MW_EN.finditer(scope)):
                        if mm.re is MW_KO:
                            val, op = float(mm.group(1).replace(",", "")), OPS[re.sub(r"\s", "", mm.group(2))]
                        else:
                            val, op = float(mm.group(2).replace(",", "")), OPS[mm.group(1).lower()]
                        bad = members[~members[cap].apply(lambda x: _cmp(float(x), op, val))]
                        claim = f"{label} 모두 용량 {op} {val:g}MW"
                        if len(bad):
                            lst = "; ".join(f"{r[name_col]} ({r[cap]:g}MW)" for _, r in bad.iterrows())
                            out.append(Finding("집합 주장", "불일치", s.doc, s.loc, s.text, claim,
                                               f"{len(bad)}건이 다름: {lst}"))
                        else:
                            out.append(Finding("집합 주장", "일치", s.doc, s.loc, s.text, claim,
                                               f"최대 {members[cap].max():g}MW"))
                break
    return out


# ------------------------------------------------------------------ 6. 판 간 일치 (주제별 건수)

COUNT_KO = re.compile(r"(\d+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:건|개\s*사업|곳)")
COUNT_EN = re.compile(r"(?<![\d.,])\b(\d{1,3}|" + "|".join(NUM_WORDS) + r")\b(?![.,]\d)(?!\s*(?:MW|GW|%|km))", re.I)


def topic_values(sents: list[Sentence], topics: list[dict]) -> list[Finding]:
    """주제별로 원고가 말한 건수를 모은다. 키워드에 가장 가까운 건수를 그 문장의 값으로 본다."""
    rows = []
    for t in topics:
        pats = {"ko": [re.compile(p, re.I) for p in t.get("ko", [])],
                "en": [re.compile(p, re.I) for p in t.get("en", [])]}
        for s in sents:
            for p in pats[s.lang]:
                m = p.search(s.text)
                if not m:
                    continue
                cre = COUNT_KO if s.lang == "ko" else COUNT_EN
                cands = []
                for c in cre.finditer(s.text):
                    n = to_int(c.group(1))
                    if n is None or (s.lang == "en" and 1900 <= n <= 2100):
                        continue
                    inside = m.start() <= c.start() < m.end()
                    side = t.get(f"{s.lang}_side")
                    if not inside and side == "before" and c.start() >= m.start():
                        continue
                    if not inside and side == "after" and c.start() < m.end():
                        continue
                    dist = 0 if inside else min(abs(c.start() - m.start()), abs(c.start() - m.end()))
                    cands.append((dist, n, c.group(0)))
                if cands:
                    d, n, tok = min(cands)
                    if d <= t.get(f"{s.lang}_max_distance", t.get("max_distance", 60)):
                        rows.append(Finding("판 간 일치", "", s.doc, s.loc, s.text, t["id"], str(n), tok))
                break
    # 같은 주제에서 값이 둘 이상이면 모두 불일치로 표시
    by = {}
    for r in rows:
        by.setdefault(r.claim, set()).add(r.data)
    for r in rows:
        r.verdict = "불일치" if len(by[r.claim]) > 1 else "일치"
        r.note = f"주제 값: {', '.join(sorted(by[r.claim], key=int))} / 이 문장: '{r.note}'"
    return rows
