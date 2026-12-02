"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-26
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("stored_path", sa.String(length=500), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(3), nullable=False),
        sa.Column("parse_status", sa.String(length=32), nullable=False),
        sa.Column("generation_status", sa.String(length=32), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_user_status", "documents", ["user_id", "parse_status", "generation_status"], unique=False)
    op.create_index("ix_documents_parse_status", "documents", ["parse_status"], unique=False)
    op.create_index("ix_documents_generation_status", "documents", ["generation_status"], unique=False)
    op.create_index("ix_documents_user_id", "documents", ["user_id"], unique=False)

    op.create_table(
        "chunks",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("doc_id", sa.BigInteger(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=500), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("paragraph", sa.Integer(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "doc_id", "chunk_index", name="uk_doc_chunk"),
    )
    op.create_index("ix_chunks_doc_id", "chunks", ["doc_id"], unique=False)
    op.create_index("ix_chunks_user_id", "chunks", ["user_id"], unique=False)

    op.create_table(
        "questions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("doc_id", sa.BigInteger(), nullable=False),
        sa.Column("chunk_id", sa.BigInteger(), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("stem", sa.Text(), nullable=False),
        sa.Column("options_json", sa.JSON(), nullable=True),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("analysis", sa.Text(), nullable=True),
        sa.Column("source_ref_json", sa.JSON(), nullable=False),
        sa.Column("difficulty", sa.SmallInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_user_doc_type", "questions", ["user_id", "doc_id", "type", "is_active"], unique=False)
    op.create_index("ix_questions_type", "questions", ["type"], unique=False)
    op.create_index("ix_questions_doc_id", "questions", ["doc_id"], unique=False)
    op.create_index("ix_questions_chunk_id", "questions", ["chunk_id"], unique=False)
    op.create_index("ix_questions_user_id", "questions", ["user_id"], unique=False)

    op.create_table(
        "answer_records",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("question_id", sa.BigInteger(), nullable=False),
        sa.Column("user_answer", sa.Text(), nullable=False),
        sa.Column("voice_input", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("feedback_json", sa.JSON(), nullable=True),
        sa.Column("answered_at", sa.DateTime(3), nullable=False),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_user_question_time", "answer_records", ["user_id", "question_id", "answered_at"], unique=False)
    op.create_index("ix_answer_records_question_id", "answer_records", ["question_id"], unique=False)
    op.create_index("ix_answer_records_answered_at", "answer_records", ["answered_at"], unique=False)
    op.create_index("ix_answer_records_user_id", "answer_records", ["user_id"], unique=False)

    op.create_table(
        "wrong_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("question_id", sa.BigInteger(), nullable=False),
        sa.Column("wrong_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("stage", sa.String(length=16), nullable=False, server_default="stage_1"),
        sa.Column("next_review_at", sa.DateTime(3), nullable=False),
        sa.Column("mastered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_wrong_at", sa.DateTime(3), nullable=False),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "question_id", name="uk_user_question"),
    )
    op.create_index("idx_next_review", "wrong_items", ["user_id", "next_review_at", "mastered"], unique=False)
    op.create_index("ix_wrong_items_question_id", "wrong_items", ["question_id"], unique=False)
    op.create_index("ix_wrong_items_next_review_at", "wrong_items", ["next_review_at"], unique=False)
    op.create_index("ix_wrong_items_user_id", "wrong_items", ["user_id"], unique=False)

    op.create_table(
        "terms",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("doc_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("definition", sa.Text(), nullable=False),
        sa.Column("source_ref_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "name", name="uk_user_term"),
    )
    op.create_index("ix_terms_doc_id", "terms", ["doc_id"], unique=False)
    op.create_index("ix_terms_user_id", "terms", ["user_id"], unique=False)

    op.create_table(
        "words",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("doc_id", sa.BigInteger(), nullable=False),
        sa.Column("word", sa.String(length=255), nullable=False),
        sa.Column("phonetic", sa.String(length=255), nullable=True),
        sa.Column("meaning", sa.String(length=500), nullable=True),
        sa.Column("audio_path", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "word", name="uk_user_word"),
    )
    op.create_index("ix_words_doc_id", "words", ["doc_id"], unique=False)
    op.create_index("ix_words_user_id", "words", ["user_id"], unique=False)

    op.create_table(
        "generation_tasks",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("doc_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(3), nullable=False),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_user_doc", "generation_tasks", ["user_id", "doc_id", "status"], unique=False)
    op.create_index("ix_generation_tasks_status", "generation_tasks", ["status"], unique=False)
    op.create_index("ix_generation_tasks_doc_id", "generation_tasks", ["doc_id"], unique=False)
    op.create_index("ix_generation_tasks_user_id", "generation_tasks", ["user_id"], unique=False)

    op.create_table(
        "term_weakness",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("term_name", sa.String(length=255), nullable=False),
        sa.Column("doc_id", sa.BigInteger(), nullable=True),
        sa.Column("question_id", sa.BigInteger(), nullable=True),
        sa.Column("total_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wrong_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_term_weakness_user_id", "term_weakness", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_table("term_weakness")
    op.drop_table("generation_tasks")
    op.drop_table("words")
    op.drop_table("terms")
    op.drop_table("wrong_items")
    op.drop_table("answer_records")
    op.drop_table("questions")
    op.drop_table("chunks")
    op.drop_table("documents")
