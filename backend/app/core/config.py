from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Study Review API"
    app_env: str = "local"
    api_prefix: str = "/api"
    debug: bool = False

    # 单用户模式：本项目仅本人本机使用，所有数据归属该用户。
    # 这是有意的设计选择而非遗漏鉴权；接入多用户时替换本项为真实身份来源即可。
    default_user_id: int = 1

    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_db: str = "study_review"
    database_url: str = ""
    redis_url: str = "redis://localhost:6379/0"
    celery_result_db: int = 1

    milvus_host: str = "localhost"
    milvus_port: int = 19530
    milvus_collection: str = "doc_chunks"

    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    llm_model: str = "Qwen/Qwen2.5-7B-Instruct"
    # Agent 用更稳的 Function Calling 型号；出题/评分仍用 llm_model
    agent_llm_model: str = "deepseek-ai/DeepSeek-V3.2"
    agent_checkpointer_path: str = "data/agent/checkpoints.sqlite"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024

    chunk_size: int = 1000
    chunk_overlap: int = 200
    wrong_answer_threshold: float = 60.0
    review_interval_days: str = "1,3,7"
    max_upload_mb: int = 50
    generation_max_concurrency: int = 2
    model_retry_times: int = 3
    enable_rerank: bool = True
    enable_voice_input: bool = True

    # 语音合成：硅基流动 MOSS-TTSD（音色格式为 「模型:音色名」）
    tts_model: str = "fnlp/MOSS-TTSD-v0.5"
    tts_voice: str = ""
    tts_timeout: float = 30.0

    # 混合检索：稠密 + BM25 → RRF → rerank（失败降级）
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_timeout: float = 15.0
    retrieval_dense_top_k: int = 20
    retrieval_bm25_top_k: int = 20
    retrieval_rerank_top_n: int = 20
    retrieval_final_k: int = 5
    rrf_k: int = 60
    enable_qa_dense: bool = True
    qa_dense_max_items: int = 2000
    qa_embeddings_path: str = "data/qa_embeddings.json"

    # AI 新闻镜像同步：默认读取 aihot.news 的 RSS 全文源
    news_sync_enabled: bool = True
    news_feed_url: str = "https://aihot.news/feed/full.xml"
    news_sync_interval_minutes: int = 30
    news_feed_timeout: float = 20.0

    # Dev-only: inject ReAct demo doc/questions when DB is empty. Keep off in normal use.
    enable_demo_seed: bool = False

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def celery_broker_url(self) -> str:
        return self.redis_url

    @property
    def celery_result_backend(self) -> str:
        base = self.redis_url.rsplit("/", 1)[0]
        return base + "/" + str(self.celery_result_db)

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def review_interval_days_list(self) -> list[int]:
        return [int(item.strip()) for item in self.review_interval_days.split(",") if item.strip()]


    @model_validator(mode="after")
    def build_database_url(self):
        if not self.database_url:
            self.database_url = (
                f"mysql+pymysql://{self.mysql_user}:{self.mysql_password}"
                f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}?charset=utf8mb4"
            )
        return self


settings = Settings()