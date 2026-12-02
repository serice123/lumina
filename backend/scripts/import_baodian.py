# -*- coding: utf-8 -*-
"""Import migrated Baodian questions into MySQL and Milvus.

Usage: python scripts/import_baodian.py
The script reads $BAODIAN_PAYLOAD (default: data/baodian/import_payload.json) and is idempotent.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.document import Document
from app.models.chunk import Chunk
from app.models.question import Question

PAYLOAD = Path(os.environ.get("BAODIAN_PAYLOAD", "data/baodian/import_payload.json"))


def main() -> int:
    if not PAYLOAD.exists():
        print("PAYLOAD_MISSING", PAYLOAD)
        return 1
    data = json.loads(PAYLOAD.read_text(encoding="utf-8"))
    db = SessionLocal()
    try:
        for table, model in (("documents", Document), ("chunks", Chunk), ("questions", Question)):
            for row in data.get(table, []):
                if db.get(model, row["id"]) is None:
                    db.add(model(**row))
        db.commit()
        print("DB_IMPORTED", data.get("counts"))
    except Exception as exc:
        db.rollback()
        print("DB_IMPORT_FAILED", type(exc).__name__, str(exc)[:200])
        return 2
    finally:
        db.close()

    try:
        from app.services import milvus_service
        from app.services.embedding_service import embed_texts
        col = milvus_service.get_collection()
        questions = data.get("questions", [])
        if questions:
            doc_ids = sorted({int(q["doc_id"]) for q in questions})
            for doc_id in doc_ids:
                try:
                    col.delete("doc_id == " + str(doc_id))
                except Exception:
                    pass
            batch_size = 32
            for start in range(0, len(questions), batch_size):
                batch = questions[start:start + batch_size]
                vectors = embed_texts([q["stem"] + "\n" + q["answer"] for q in batch])
                entities = [[], [], [], [], [], [], [], []]
                for q, vec in zip(batch, vectors):
                    meta = milvus_service.build_metadata(
                        {"source": q["source_ref_json"].get("source", ""), "chunk_index": q["chunk_id"]},
                        doc_id=q["doc_id"], user_id=q["user_id"],
                    )
                    values = [int(q["chunk_id"]), int(q["doc_id"]), int(q["user_id"]),
                              int(meta["chunk_index"]), str(meta["source"])[:400],
                              int(meta["page"]), int(meta["paragraph"]), list(vec)]
                    for target, value in zip(entities, values):
                        target.append(value)
                if entities[0]:
                    col.insert(entities)
            col.flush()
        print("MILVUS_IMPORTED", len(questions))
    except Exception as exc:
        print("MILVUS_IMPORT_FAILED", type(exc).__name__, str(exc)[:200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
