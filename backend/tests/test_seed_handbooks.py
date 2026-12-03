import os

os.environ.setdefault("STUDY_REVIEW_TEST_MODE", "1")

from app import seed_handbooks


def test_seed_disabled_in_test_mode():
    assert seed_handbooks.load_seed() == {"documents": 0, "questions": 0, "terms": 0, "words": 0}


def test_manifest_counts_match_files():
    manifest = seed_handbooks.MANIFEST
    if not manifest.exists():
        return
    import json

    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["counts"]["documents"] == len(seed_handbooks._load_json(data["documents_file"]))
    assert data["counts"]["questions"] == len(seed_handbooks._load_jsonl(data["questions_file"]))
    assert data["counts"]["terms"] == len(seed_handbooks._load_jsonl(data["terms_file"]))
    assert data["counts"]["words"] == len(seed_handbooks._load_jsonl(data["words_file"]))
