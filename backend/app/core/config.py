import base64
import binascii
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
import warnings


class _Base(BaseSettings):
    @staticmethod
    @lru_cache
    def get_env_file_path() -> tuple[str | Path, ...] | str | Path | None:
        root = Path(__file__).resolve().parent.parent.parent.parent
        environment = os.getenv("ENVIRONMENT") or "dev"
        if environment == "dev":
            return root / ".env.example"
        elif environment == "prod":
            return root / ".env.prod"
        return None

    model_config = SettingsConfigDict(
        env_file=get_env_file_path(),
        env_ignore_empty=True,
        env_file_encoding="utf-8",
        env_prefix="SOURCE_CONTEXT_",
        case_sensitive=False,
        extra="ignore",
    )


class SecuritySettings(_Base):
    secret_key: SecretStr = Field()
    """ENV: ``SOURCE_CONTEXT_SECRET_KEY``"""

    algorithm: Literal["HS256"] = Field(default="HS256")
    """ENV: ``SOURCE_CONTEXT_ALGORITHM``"""

    access_token_expire_minutes: int = Field(default=60 * 24, gt=0)
    """ENV: ``SOURCE_CONTEXT_ACCESS_TOKEN_EXPIRE_MINUTES``"""

    refresh_token_expire_minutes: int = Field(default=7 * 24 * 60, gt=0)
    """ENV: ``SOURCE_CONTEXT_REFRESH_TOKEN_EXPIRE_MINUTES``"""


class PostgresSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_POSTGRES_")

    host: str = Field()
    """ENV: ``SOURCE_CONTEXT_POSTGRES_HOST``"""

    port: int = Field()
    """ENV: ``SOURCE_CONTEXT_POSTGRES_PORT``"""

    db: str = Field()
    """ENV: ``SOURCE_CONTEXT_POSTGRES_DB``"""

    user: str = Field()
    """ENV: ``SOURCE_CONTEXT_POSTGRES_USER``"""

    password: SecretStr = Field()
    """ENV: ``SOURCE_CONTEXT_POSTGRES_PASSWORD``"""

    def _build_url(self, driver: str) -> str:
        return (
            f"postgresql+{driver}://"
            f"{self.user}:"
            f"{self.password.get_secret_value()}@"
            f"{self.host}:"
            f"{self.port}/"
            f"{self.db}"
        )

    @property
    def database_url(self) -> str:
        """Synchronous PostgreSQL connection URL (contains the password)."""
        return self._build_url("psycopg")

    @property
    def async_database_url(self) -> str:
        """Asynchronous PostgreSQL connection URL (contains the password)."""
        return self._build_url("asyncpg")


class Neo4jSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_NEO4J_")

    host: str = Field()
    """ENV: ``SOURCE_CONTEXT_NEO4J_HOST``"""

    port: int = Field()
    """ENV: ``SOURCE_CONTEXT_NEO4J_PORT``"""

    user: str = Field()
    """ENV: ``SOURCE_CONTEXT_NEO4J_USER``"""

    password: SecretStr = Field()
    """ENV: ``SOURCE_CONTEXT_NEO4J_PASSWORD``"""

    @property
    def uri(self) -> str:
        """Neo4j URI for neomodel, not Neo4j driver (contains the password).

        Format: bolt://[user]:[password]@[host]:[bolt_port]
        """
        return (
            f"bolt://{self.user}:{self.password.get_secret_value()}@"
            f"{self.host}:{self.port}"
        )


class QdrantSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_QDRANT_")

    host: str = Field()
    """ENV: ``SOURCE_CONTEXT_QDRANT_HOST``"""

    port: int = Field()
    """ENV: ``SOURCE_CONTEXT_QDRANT_PORT``"""

    grpc_port: int = Field()
    """ENV: ``SOURCE_CONTEXT_QDRANT_GRPC_PORT``"""

    api_key: SecretStr | None = Field(default=None)
    """ENV: ``SOURCE_CONTEXT_QDRANT_API_KEY``"""

    collection_name: str = Field()
    """ENV: ``SOURCE_CONTEXT_QDRANT_COLLECTION_NAME``"""


class RedisSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_REDIS_")

    host: str = Field()
    """ENV: ``SOURCE_CONTEXT_REDIS_HOST``"""

    port: int = Field()
    """ENV: ``SOURCE_CONTEXT_REDIS_PORT``"""

    user: str = Field()
    """ENV: ``SOURCE_CONTEXT_REDIS_USER``"""

    password: SecretStr = Field()
    """ENV: ``SOURCE_CONTEXT_REDIS_PASSWORD``"""

    def url(self, db: int = 0) -> str:
        """Redis connection URL (contains the password)."""
        password = self.password.get_secret_value()
        # Without a user, the URL takes the form redis://:password@host:port/db.
        return f"redis://{self.user}:{password}@{self.host}:{self.port}/{db}"


class S3Settings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_S3_")

    bucket: str = Field()
    """ENV: ``SOURCE_CONTEXT_S3_BUCKET``"""

    endpoint: str = Field(default="http://minio:9000")
    """ENV: ``SOURCE_CONTEXT_S3_ENDPOINT``"""

    access_key: str = Field()
    """ENV: ``SOURCE_CONTEXT_S3_ACCESS_KEY``"""

    secret_key: SecretStr = Field()
    """ENV: ``SOURCE_CONTEXT_S3_SECRET_KEY``"""


class LLMSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_LLM_")

    provider: Literal["openai", "ollama"] | None = Field(default=None)
    """ENV: ``SOURCE_CONTEXT_LLM_PROVIDER``"""

    base_url: str | None = Field(default=None)
    """ENV: ``SOURCE_CONTEXT_LLM_BASE_URL``"""

    api_key: SecretStr = Field()
    """ENV: ``SOURCE_CONTEXT_LLM_API_KEY``"""

    model: str = Field()
    """ENV: ``SOURCE_CONTEXT_LLM_MODEL``"""

    @model_validator(mode="after")
    def _after_validation(self) -> Self:
        warnings.warn(
            "No LLM provider configured. Code summaries will be generated without an LLM, "
            "which may negatively affect embedding quality."
        )
        return self


    # indexing_mode: Literal["no_llm", "llm"] = Field(default="no_llm")
    # """ENV: ``SOURCE_CONTEXT_INDEXING_MODE``"""

    # Local SLM
    # local_slm_model_path: Path = Field(
    #     default=Path("app/embedding/Phi-4-mini-instruct-Q4_K_M.gguf")
    # )
    # """ENV: ``SOURCE_CONTEXT_LOCAL_SLM_MODEL_PATH``"""
    #
    # local_slm_n_ctx: int = Field(default=4096)
    # """ENV: ``SOURCE_CONTEXT_LOCAL_SLM_N_CTX``"""
    #
    # local_slm_n_threads: int | None = Field(default=None)
    # """ENV: ``SOURCE_CONTEXT_LOCAL_SLM_N_THREADS``"""
    #
    # local_slm_n_gpu_layers: int = Field(default=0)
    # """ENV: ``SOURCE_CONTEXT_LOCAL_SLM_N_GPU_LAYERS``"""

    # @field_validator("llm_provider", mode="before")
    # @classmethod
    # def validate_llm_provider(cls, v: Any) -> str:
    #     """Normalizes LLM provider selection, falling back to 'openai'."""
    #     if not v or (isinstance(v, str) and not v.strip()):
    #         return "openai"
    #     val = str(v).strip().lower()
    #     if val in ("openai", "local_slm"):
    #         return val
    #     return "openai"

    # @field_validator("indexing_mode", mode="before")
    # @classmethod
    # def validate_indexing_mode(cls, v: Any) -> str:
    #     """Normalizes indexing mode selection ('no_llm' or 'llm')."""
    #     if not v or (isinstance(v, str) and not v.strip()):
    #         return "no_llm"
    #     val = str(v).strip().lower()
    #     if val in ("llm", "openai", "local_slm"):
    #         return "llm"
    #     return "no_llm"


class EmbeddingSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_EMBEDDING_")

    provider: Literal["voyage", "ollama"] = Field()
    """ENV: ``SOURCE_CONTEXT_EMBEDDING_PROVIDER``"""

    base_url: str | None = Field(default=None)
    """ENV: ``SOURCE_CONTEXT_EMBEDDING_BASE_URL``"""

    api_key: SecretStr = Field()
    """ENV: ``SOURCE_CONTEXT_EMBEDDING_API_KEY``"""

    model: str = Field()
    """ENV: ``SOURCE_CONTEXT_EMBEDDING_MODEL``"""

    dimensions: int = Field(gt=0)
    """ENV: ``SOURCE_CONTEXT_EMBEDDING_DIMENSIONS``"""


class SMTPSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_SMTP_")

    server: str = Field()
    """ENV: ``SOURCE_CONTEXT_SMTP_SERVER``"""

    port: int = Field()
    """ENV: ``SOURCE_CONTEXT_SMTP_PORT``"""

    user: str = Field()
    """ENV: ``SOURCE_CONTEXT_SMTP_USER``"""

    password: SecretStr = Field()
    """ENV: ``SOURCE_CONTEXT_SMTP_PASSWORD``"""

    send_mail_from: str = Field()
    """ENV: ``SOURCE_CONTEXT_SMTP_SEND_MAIL_FROM``"""

    use_tls: bool = Field()
    """ENV: ``SOURCE_CONTEXT_SMTP_USE_TLS``"""


class GitSettings(_Base):
    repository_workspace_root: Path = Field(default=Path("/workspace-repositories"))
    """ENV: ``SOURCE_CONTEXT_REPOSITORY_WORKSPACE_ROOT``"""

    scanner_max_file_size_bytes: int = Field(default=1_000_000, gt=0)
    """ENV: ``SOURCE_CONTEXT_SCANNER_MAX_FILE_SIZE_BYTES``"""

    git_command_timeout_seconds: int = Field(default=120, gt=0)
    """ENV: ``SOURCE_CONTEXT_GIT_COMMAND_TIMEOUT_SECONDS``"""


class GitHubSettings(_Base):
    model_config = SettingsConfigDict(env_prefix="SOURCE_CONTEXT_GITHUB_")

    webhook_secret: SecretStr = Field(default=SecretStr(""))
    """ENV: ``SOURCE_CONTEXT_GITHUB_WEBHOOK_SECRET``"""

    app_name: str = Field()
    """ENV: ``SOURCE_CONTEXT_GITHUB_APP_NAME``"""

    app_id: str = Field()
    """ENV: ``SOURCE_CONTEXT_GITHUB_APP_ID``"""

    app_private_key_path: Path | None = Field(default=None)
    """ENV: ``SOURCE_CONTEXT_GITHUB_APP_PRIVATE_KEY_PATH``"""

    app_private_key: SecretStr = Field(validation_alias="SOURCE_CONTEXT_GITHUB_APP_PRIVATE_KEY_BASE64")
    """
    GitHub App private key (PEM), used to sign JWTs for GitHub API auth.
    
    ENV: ``SOURCE_CONTEXT_GITHUB_APP_PRIVATE_KEY_BASE64`` Base64-encoded ``.pem`` content 
    (``base64 -w 0 private_key.pem``);decoded to PEM on load.
    """

    @field_validator("app_private_key", mode="before")
    @classmethod
    def decode_base64_app_private_key(cls, v: SecretStr | str) -> SecretStr:
        if isinstance(v, SecretStr):
            raw = v.get_secret_value()
        else:
            raw = v
        if not raw:
            return v
        try:
            decoded = base64.b64decode(raw).decode("utf-8")
            return SecretStr(decoded)
        except (binascii.Error, UnicodeDecodeError) as exc:
            raise ValueError(
                "SOURCE_CONTEXT_GITHUB_APP_PRIVATE_KEY_BASE64 is not valid Base64"
            ) from exc


class Settings(_Base):
    app_name: str = Field()
    """ENV: ``SOURCE_CONTEXT_APP_NAME``"""

    app_version: str = Field()
    """ENV: ``SOURCE_CONTEXT_APP_VERSION``"""

    environment: Literal["dev", "prod"] = Field()
    """ENV: ``SOURCE_CONTEXT_ENVIRONMENT``"""


    debug: bool = Field()
    """ENV: ``SOURCE_CONTEXT_DEBUG``"""

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field()
    """ENV: ``SOURCE_CONTEXT_LOG_LEVEL``"""

    log_format: Literal["plain", "json"] = Field()
    """ENV: ``SOURCE_CONTEXT_LOG_FORMAT``"""

    frontend_url: str = Field()
    """ENV: ``SOURCE_CONTEXT_FRONTEND_URL``"""

    security: SecuritySettings = Field(default_factory=SecuritySettings)

    # Infrastructure
    postgres: PostgresSettings = Field(default_factory=PostgresSettings)
    neo4j: Neo4jSettings = Field(default_factory=Neo4jSettings)
    qdrant: QdrantSettings = Field(default_factory=QdrantSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    s3: S3Settings = Field(default_factory=S3Settings)

    # Integrations Service Settings
    llm: LLMSettings = Field(default_factory=LLMSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    smtp: SMTPSettings = Field(default_factory=SMTPSettings)
    git: GitSettings = Field(default_factory=GitSettings)
    github: GitHubSettings = Field(default_factory=GitHubSettings)

    @property
    def celery_broker_url(self) -> str:
        return self.redis.url(db=1)

    @property
    def celery_backend_url(self) -> str:
        return self.redis.url(db=1)

    # Custom validator
    @field_validator("environment", mode="before")
    @classmethod
    def _validate_environment(cls, v: Any) -> Any:
        """Accepts the long forms 'development' / 'production'."""
        if isinstance(v, str):
            val = v.strip().lower()
            return {"development": "dev", "production": "prod"}.get(val, val)
        return v

    @model_validator(mode="after")
    def _enforce_non_default_secret(self) -> Self:
        def _check(var_name: str, value: SecretStr | str) -> None:
            if isinstance(value, SecretStr):
                value = value.get_secret_value()
            if value == "changethis":
                message = (
                    f'The value of {var_name} is "changethis", '
                    "for security, please change it, at least for deployments."
                )
                if self.environment == "dev":
                    warnings.warn(message)
                else:
                    raise ValueError(message)

        secrets: list[tuple[str, SecretStr | str]] = [
            ("SOURCE_CONTEXT_SECRET_KEY", self.security.secret_key),
            ("SOURCE_CONTEXT_POSTGRES_PASSWORD", self.postgres.password),
            ("SOURCE_CONTEXT_NEO4J_PASSWORD", self.neo4j.password),
            ("SOURCE_CONTEXT_QDRANT_API_KEY", self.qdrant.api_key),
            ("SOURCE_CONTEXT_REDIS_PASSWORD", self.redis.password),
            ("SOURCE_CONTEXT_S3_SECRET_KEY", self.s3.secret_key),
            ("SOURCE_CONTEXT_OPENAI_API_KEY", self.llm.api_key),
            ("SOURCE_CONTEXT_VOYAGE_API_KEY", self.embedding.api_key),
            ("SOURCE_CONTEXT_SMTP_PASSWORD", self.smtp.password),
            ("SOURCE_CONTEXT_GITHUB_WEBHOOK_SECRET", self.github.webhook_secret),
            ("SOURCE_CONTEXT_GITHUB_APP_PRIVATE_KEY", self.github.app_private_key),
        ]
        for s in secrets:
            _check(s[0], s[1])
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings."""
    return Settings()


settings: Settings = get_settings()
