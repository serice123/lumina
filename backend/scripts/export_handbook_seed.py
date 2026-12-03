# -*- coding: utf-8 -*-
"""Export bundled handbook rows from MySQL into versioned seed assets.

Usage: cd backend && .venv/Scripts/python.exe scripts/export_handbook_seed.py
This reads only documents/questions/terms/words selected by doc id and writes JSON/JSONL.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.models.document import Document
from app.models.question import Question
from app.models.term import Term
from app.models.word import Word

DOC_IDS = (9000001, 9000012)
OUT_DIR = Path(__file__).resolve().parents[1] / "app" / "seed_data"


def dump_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def rows_to_dicts(rows):
    return [{key: dump_value(value) for key, value in row.__dict__.items() if not key.startswith("_sa_")} for row in rows]


def write_json(name: str, rows: list[dict]) -> None:
    (OUT_DIR / name).write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(name: str, rows: list[dict]) -> None:
    with (OUT_DIR / name).open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        docs = rows_to_dicts(db.query(Document).filter(Document.id.in_(DOC_IDS)).order_by(Document.id).all())
        questions = rows_to_dicts(db.query(Question).filter(Question.doc_id.in_(DOC_IDS)).order_by(Question.id).all())
        terms = rows_to_dicts(db.query(Term).filter(Term.doc_id.in_(DOC_IDS)).order_by(Term.id).all())
        words = rows_to_dicts(db.query(Word).filter(Word.doc_id.in_(DOC_IDS)).order_by(Word.id).all())
    finally:
        db.close()
    for row in words:
        row["audio_path"] = None
    write_json("documents.json", docs)
    write_jsonl("questions.jsonl", questions)
    write_jsonl("terms.jsonl", terms)
    write_jsonl("words.jsonl", words)
    manifest = {
        "version": 1,
        "name": "study-review-baodian-seed",
        "description": "Interview questions plus terminology and word cards bundled with the repository. Imported idempotently at API startup.",
        "counts": {"documents": len(docs), "questions": len(questions), "terms": len(terms), "words": len(words)},
        "documents_file": "documents.json",
        "questions_file": "questions.jsonl",
        "terms_file": "terms.jsonl",
        "words_file": "words.jsonl",
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
