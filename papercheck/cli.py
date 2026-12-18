"""실행: python -m papercheck <설정.yaml> --base <작업 폴더> --out <보고서 폴더>"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
from collections import Counter
from pathlib import Path

import yaml

from . import checks, data, extract

ORDER = {"불일치": 0, "확인 불가": 1, "일치": 2}


def run(cfg_path: Path, base: Path) -> tuple[list[checks.Finding], dict]:
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    docs, missing = {}, []
    for name, d in cfg["documents"].items():
        p = base / d["path"]
        if not p.exists():
            missing.append(f"{name} ({d['path']})")
            continue
        docs[name] = (d, extract.load(name, p))
    df = data.load_cases(cfg, base)
    res_paths = [base / p for p in cfg.get("results", [])]
    found = data.result_numbers(res_paths)
    header = data.result_header(res_paths)

    out: list[checks.Finding] = []
    all_sents = []
    for name, (d, sents) in docs.items():
        all_sents += sents
        if d.get("decimals"):
            out += checks.check_decimals(sents, found, cfg.get("verified_decimals", {}))
    out += checks.check_versions(all_sents, header)
    out += checks.check_unconfirmed(all_sents)
    out += checks.check_counts(all_sents, df, cfg.get("counts", []))
    out += checks.check_set_claims(all_sents, df, cfg)
    out += checks.topic_values(all_sents, cfg.get("topics", []))
    meta = {"docs": {k: len(v[1]) for k, v in docs.items()}, "missing": missing, "cases": len(df),
            "results": [str(p.relative_to(base)) for p in res_paths]}
    return out, meta


def write_report(findings, meta, out_dir: Path, title: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.date.today().isoformat()
    with open(out_dir / "findings.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["검사", "판정", "문서", "위치", "원고 주장", "자료", "비고", "문장"])
        for x in sorted(findings, key=lambda x: (x.check, ORDER[x.verdict], x.doc)):
            w.writerow([x.check, x.verdict, x.doc, x.loc, x.claim, x.data, x.note, x.sentence])

    def cell(t: str) -> str:
        return t.replace("|", "\\|").replace("\n", " ")

    lines = [f"# {title}", "", f"실행일 {stamp}. 원고 문장은 고치지 않고 불일치만 보고한다. 판정과 수정은 저자가 한다.", "",
             "## 대조한 파일", ""]
    for k, n in meta["docs"].items():
        lines.append(f"- {k}: 문장 {n}개")
    for m in meta["missing"]:
        lines.append(f"- **없음**: {m}")
    lines += [f"- 결과 파일: {', '.join(meta['results'])}", f"- 코딩표 사례: {meta['cases']}건", "",
              "## 요약", "", "| 검사 | 불일치 | 확인 불가 | 일치 |", "|---|---|---|---|"]
    cnt = Counter((f.check, f.verdict) for f in findings)
    checks_order = list(dict.fromkeys(f.check for f in findings))
    for c in checks_order:
        lines.append(f"| {c} | {cnt[(c, '불일치')]} | {cnt[(c, '확인 불가')]} | {cnt[(c, '일치')]} |")

    for c in checks_order:
        rows = [f for f in findings if f.check == c and f.verdict != "일치"]
        if c == "판 간 일치":
            rows = [f for f in findings if f.check == c]
            topics = list(dict.fromkeys(f.claim for f in rows))
            lines += ["", f"## {c}", ""]
            for t in topics:
                tr = [f for f in rows if f.claim == t]
                flag = "불일치" if tr[0].verdict == "불일치" else "일치"
                lines += [f"### {t} — {flag}", "", "| 문서 | 위치 | 값 | 문장 |", "|---|---|---|---|"]
                for f in tr:
                    lines.append(f"| {f.doc} | {f.loc} | **{f.data}** | {cell(f.sentence[:220])} |")
                lines.append("")
            continue
        if not rows:
            continue
        lines += ["", f"## {c}", "", "| 판정 | 문서 | 위치 | 원고 | 자료 | 문장 |", "|---|---|---|---|---|---|"]
        for f in sorted(rows, key=lambda x: (ORDER[x.verdict], x.doc)):
            lines.append(f"| {f.verdict} | {f.doc} | {f.loc} | {cell(f.claim)} | {cell(f.data)} | {cell(f.sentence[:220])} |")
    p = out_dir / "report.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def main() -> None:
    ap = argparse.ArgumentParser(description="원고 수치·판 일치 검사")
    ap.add_argument("config", type=Path)
    ap.add_argument("--base", type=Path, default=Path("."))
    ap.add_argument("--out", type=Path, default=Path("reports"))
    a = ap.parse_args()
    findings, meta = run(a.config, a.base)
    p = write_report(findings, meta, a.out, f"원고 대조 보고서 — {a.config.stem}")
    c = Counter(f.verdict for f in findings)
    print(f"{p}  불일치 {c['불일치']} / 확인 불가 {c['확인 불가']} / 일치 {c['일치']}")


if __name__ == "__main__":
    main()
