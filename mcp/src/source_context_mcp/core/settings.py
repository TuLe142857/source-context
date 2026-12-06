import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, SecretStr, field_validator
from pydantic_settings import BaseSettings, JsonConfigSettingsSource, PydanticBaseSettingsSource, SettingsConfigDict

CONFIG_DIR = Path.home() / ".source_context_mcp"
CONFIG_FILE = CONFIG_DIR / "config.json"


class PathMapping(BaseModel):
    """Workspace/repository a local directory maps to (a value of ``Settings.path_mappings``)."""

    workspace_id: int | None = None
    """Workspace ID."""

    repository_id: int | None = None
    """Repository ID."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        json_file=CONFIG_FILE,
        json_file_encoding="utf-8",
    )

    server_url: str = "http://localhost:8000/mcp/v1"
    """Server URL. Include prefix. Default: http://localhost:8000/mcp/v1"""

    token: SecretStr | None = None
    """Personal Access Token (PAT) generated on the REST API server. ``None`` when not configured."""

    path_mappings: dict[str, PathMapping] = {}
    """Map [host path, PathMapping]. The host path is matched exactly against the path the agent sends."""

    @field_validator("token", mode="before")
    @classmethod
    def _empty_token_is_none(cls, value: Any) -> Any:
        """Treat an empty or blank token (e.g. ``"token": ""`` or ``run --token ""``) as not configured."""
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if isinstance(raw, str) and not raw.strip():
            return None
        return value

    def get_path_mapping(self, path: str) -> PathMapping | None:
        """Return the mapping of ``path`` (exact match), or ``None`` if it is not mapped."""
        return self.path_mappings.get(path)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ):
        return (
            init_settings,
            JsonConfigSettingsSource(settings_cls),
        )


@lru_cache
def get_settings(
    server_url_override: str | None = None,
    token_override: str | None = None,
) -> Settings:
    """
    Load settings from the config file. Non-None overrides replace the saved values in memory only
    (the config file is not changed).

    Cached per arguments: the returned instance is shared, so change it with ``model_copy(update=...)``.
    ``write_settings`` clears the cache.
    """
    overrides: dict[str, Any] = {}
    if server_url_override is not None:
        overrides["server_url"] = server_url_override
    if token_override is not None:
        overrides["token"] = token_override

    # Fields not overridden are read from the config file
    return Settings(**overrides)


def write_settings(settings: Settings):
    """
    Write settings to config file. Reset cache of ``get_settings()``
    """
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    data = {
        k: (v.get_secret_value() if hasattr(v, "get_secret_value") else v)
        for k, v in settings.model_dump(exclude_none=True).items()
    }

    with CONFIG_FILE.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")

    # clear old cache
    get_settings.cache_clear()
