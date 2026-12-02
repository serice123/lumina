# -*- coding: utf-8 -*-
"""Scrape billycoder 术语宝典 (109 terms) into MySQL terms/words tables.

Uses shuyu20261126/manifest.js for real HTML paths (p0_001_对齐.html style).
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://www.billycoder.cn/wolin/shuyu20261126"
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "shuyu_terms.json"
MANIFEST_LOCAL = Path(__file__).resolve().parents[1] / "data" / "shuyu_manifest.js"


def split_title(title: str) -> tuple[str, str | None]:
    # "001 [P0] 对齐（Alignment）" -> strip leading index/priority
    clean = re.sub(r"^\d+\s*\[P[012]\]\s*", "", title.strip())
    m = re.match(r"^(.+?)（([^）]+)）$", clean)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    m = re.match(r"^([A-Za-z][A-Za-z0-9 /_.+-]*)(?:（([^）]+)）)?$", clean)
    if m:
        en = m.group(1).strip()
        zh = m.group(2).strip() if m.group(2) else None
        return zh or en, en if zh else (en if re.search(r"[A-Za-z]", en) else None)
    return clean, None


class OneLinerParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._capture = False
        self._depth = 0
        self.parts: list[str] = []
        self.en_name = ""
        self.h1 = ""
        self._want_p = False
        self._buf: list[str] = []
        self._bucket = ""

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        cls = attrs_dict.get("class", "")
        if tag == "p" and "en" in cls.split():
            self._capture = True
            self._depth = 1
            self._bucket = "en"
            self._buf = []
            return
        if tag == "h1":
            self._capture = True
            self._depth = 1
            self._bucket = "h1"
            self._buf = []
            return
        if tag == "h2":
            self._capture = True
            self._depth = 1
            self._bucket = "h2"
            self._buf = []
            return
        if self._want_p and tag == "p":
            self._capture = True
            self._depth = 1
            self._bucket = "one"
            self._want_p = False
            self._buf = []

    def handle_endtag(self, tag):
        if not self._capture:
            return
        if tag in {"p", "h1", "h2"}:
            self._depth -= 1
            if self._depth <= 0:
                text = "".join(self._buf).strip()
                if self._bucket == "en":
                    self.en_name = text
                elif self._bucket == "h1":
                    self.h1 = text
                elif self._bucket == "h2":
                    if "一句话" in text:
                        self._want_p = True
                elif self._bucket == "one" and text and not self.parts:
                    self.parts.append(text)
                self._capture = False
                self._buf = []

    def handle_data(self, data):
        if self._capture:
            self._buf.append(data)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 study-review-importer"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def load_manifest() -> list[dict]:
    text = ""
    if MANIFEST_LOCAL.exists():
        text = MANIFEST_LOCAL.read_text(encoding="utf-8")
    else:
        text = fetch(f"{BASE}/manifest.js")
        MANIFEST_LOCAL.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST_LOCAL.write_text(text, encoding="utf-8")
    m = re.search(r"window\.INTERVIEW_MANIFEST\s*=\s*(\[.*\])\s*;?\s*$", text, flags=re.S)
    if not m:
        raise RuntimeError("cannot parse INTERVIEW_MANIFEST")
    tree = json.loads(m.group(1))
    rows: list[dict] = []
    for cat in tree:
        category = str(cat.get("title") or "")
        folder = str(cat.get("path") or "")
        for article in cat.get("children") or []:
            title_full = str(article.get("title") or "")
            path = str(article.get("path") or "")
            section = str(article.get("section") or "")
            id_m = re.match(r"^(\d+)", title_full.strip())
            prio_m = re.search(r"\[(P[012])\]", title_full)
            title_clean = re.sub(r"^\d+\s*\[P[012]\]\s*", "", title_full).strip()
            rows.append(
                {
                    "id": id_m.group(1) if id_m else f"{len(rows)+1:03d}",
                    "priority": (prio_m.group(1) if prio_m else "P0").lower(),
                    "title": title_clean,
                    "title_full": title_full,
                    "category": category,
                    "folder": folder,
                    "rel_path": path,
                    "section": section,
                }
            )
    return rows


def scrape_one(item: dict) -> dict:
    path = item["rel_path"]
    url = f"{BASE}/{urllib.parse.quote(path)}"
    html = fetch(url)
    parser = OneLinerParser()
    parser.feed(html)
    zh, en = split_title(item["title"])
    definition = parser.parts[0] if parser.parts else ""
    if not definition:
        m = re.search(r"一句话[\s\S]*?<p>(.*?)</p>", html)
        if m:
            definition = re.sub(r"<[^>]+>", "", m.group(1)).strip()
    return {
        **item,
        "name": item["title"],
        "name_zh": zh,
        "name_en": en or (parser.en_name or None) or None,
        "definition": definition or f"{item['title']}（术语宝典条目）",
        "source_url": url,
    }


def import_to_db(rows: list[dict]) -> tuple[int, int]:
    import sys

    backend_root = Path(__file__).resolve().parents[1]
    if str(backend_root) not in sys.path:
        sys.path.insert(0, str(backend_root))
    from app.core.database import SessionLocal
    from app.services import term_service, word_service

    db = SessionLocal()
    term_n = word_n = 0
    try:
        handbook_doc_id = 9000001
        for row in rows:
            term_service.upsert_term(
                db,
                doc_id=handbook_doc_id,
                name=row["name"],
                definition=row["definition"],
                source_ref={
                    "doc_name": "术语宝典 shuyu20261126",
                    "category": row["category"],
                    "priority": str(row["priority"]).upper(),
                    "source": row.get("source_url"),
                    "handbook_id": row["id"],
                    "origin": "handbook_import",
                },
                user_id=1,
            )
            term_n += 1
            en = row.get("name_en")
            if en and re.search(r"[A-Za-z]", str(en)):
                word = re.sub(r"\s+", " ", str(en)).strip()
                if 1 < len(word) <= 255:
                    word_service.upsert_word(
                        db,
                        doc_id=handbook_doc_id,
                        word=word,
                        phonetic=None,
                        meaning=row["definition"][:500],
                        user_id=1,
                        generate_audio=False,
                    )
                    word_n += 1
        return term_n, word_n
    finally:
        db.close()


def main() -> None:
    catalog = load_manifest()
    print("manifest articles", len(catalog))
    results = []
    failed = []
    for idx, item in enumerate(catalog, 1):
        try:
            row = scrape_one(item)
            results.append(row)
            print(f"[{idx}/{len(catalog)}] OK {row['name']} :: {row['definition'][:48]}")
        except Exception as exc:
            failed.append({"item": item, "error": str(exc)})
            print(f"[{idx}/{len(catalog)}] FAIL {item['title']} :: {exc}")
        time.sleep(0.03)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"items": results, "failed": failed}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", OUT, "ok", len(results), "failed", len(failed))
    term_n, word_n = import_to_db(results)
    print("imported terms", term_n, "words", word_n)


if __name__ == "__main__":
    main()
