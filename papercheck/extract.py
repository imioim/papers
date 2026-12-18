"""원고 파일(PDF, HWPX, DOCX, HTML, MD, TXT)에서 문장 목록을 뽑는다.

문장은 원문 그대로 두고 고치지 않는다. 쪽 번호나 문단 위치를 함께 남겨
보고서에서 원고의 어느 곳인지 찾을 수 있게 한다.
"""
from __future__ import annotations

import html
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path

HANGUL = re.compile(r"[\uac00-\ud7a3]")


@dataclass
class Sentence:
    doc: str          # 문서 이름(설정 파일의 키)
    loc: str          # 위치: "p.12" 또는 "para 34"
    text: str

    @property
    def lang(self) -> str:
        return "ko" if HANGUL.search(self.text) else "en"


# ---------------------------------------------------------------- 파일별 추출

def _pdf_pages(path: Path) -> list[str]:
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"],
                             capture_output=True, check=True).stdout.decode("utf-8", "replace")
        return out.split("\f")
    from pypdf import PdfReader  # 대안
    return [p.extract_text() or "" for p in PdfReader(str(path)).pages]


def _xml_text(xml: str, para_tag: str) -> list[str]:
    paras = re.split(rf"</{para_tag}>", xml)
    out = []
    for p in paras:
        t = re.sub(r"<[^>]+>", "", p)
        t = html.unescape(t).strip()
        if t:
            out.append(t)
    return out


def _hwpx_paras(path: Path) -> list[str]:
    paras: list[str] = []
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist() if re.match(r"Contents/section\d+\.xml", n))
        for n in names:
            xml = z.read(n).decode("utf-8", "replace")
            # 글자는 <hp:t> 안에 있다. 문단은 </hp:p>로 끝난다.
            for p in re.split(r"</hp:p>", xml):
                t = "".join(re.findall(r"<hp:t[^>]*>(.*?)</hp:t>", p, flags=re.S))
                t = html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
                if t:
                    paras.append(t)
    return paras


def _docx_paras(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    out = []
    for p in re.split(r"</w:p>", xml):
        t = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S))
        t = html.unescape(t).strip()
        if t:
            out.append(t)
    return out


def _html_paras(path: Path) -> list[str]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    blocks = re.split(r"(?i)</(?:p|li|h[1-6]|td|th|div|blockquote)>", raw)
    out = []
    for b in blocks:
        t = html.unescape(re.sub(r"<[^>]+>", " ", b))
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            out.append(t)
    return out


# ---------------------------------------------------------------- 줄 잇기와 문장 나누기

PAGE_NO = re.compile(r"^\s*[-–]?\s*\d{1,3}\s*[-–]?\s*$")


def _join_lines(text: str) -> str:
    """PDF 줄바꿈을 잇는다. 한글끼리 끊긴 줄은 붙이고, 그 밖에는 공백을 둔다."""
    lines = [l.rstrip() for l in text.splitlines()]
    out = ""
    for l in lines:
        s = l.strip()
        if not s:
            out += "\n\n"
            continue
        if PAGE_NO.match(s):
            continue
        if not out or out.endswith("\n\n"):
            out += s
        elif HANGUL.match(out[-1:]) and HANGUL.match(s[:1]):
            out += s
        elif out.endswith("-") and s[:1].islower():
            out = out[:-1] + s
        else:
            out += " " + s
    return out


SENT_END = re.compile(r"(?<=[.!?。])\s+(?=[\"'“(A-Z가-힣0-9①-⑳])|(?<=다\.)\s*(?=\S)")


def split_sentences(block: str) -> list[str]:
    block = re.sub(r"[ \t]+", " ", block).strip()
    parts = SENT_END.split(block)
    return [p.strip() for p in parts if p and len(p.strip()) > 1]


def load(doc: str, path: str | Path) -> list[Sentence]:
    path = Path(path)
    ext = path.suffix.lower()
    sents: list[Sentence] = []
    if ext == ".pdf":
        for i, page in enumerate(_pdf_pages(path), 1):
            for para in _join_lines(page).split("\n\n"):
                for s in split_sentences(para):
                    sents.append(Sentence(doc, f"p.{i}", s))
        return sents
    if ext == ".hwpx":
        paras = _hwpx_paras(path)
    elif ext == ".docx":
        paras = _docx_paras(path)
    elif ext in (".html", ".htm"):
        paras = _html_paras(path)
    else:  # .md, .txt
        paras = [p for p in _join_lines(path.read_text(encoding="utf-8", errors="replace")).split("\n\n")]
    for i, para in enumerate(paras, 1):
        for s in split_sentences(para):
            sents.append(Sentence(doc, f"para {i}", s))
    return sents
