import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, JsonConfigSettingsSource, PydanticBaseSettingsSource, SettingsConfigDict

CONFIG_DIR = Path.home() / ".source_context_mcp"
CONFIG_FILE = CONFIG_DIR / "config.json"


class PathSetting(BaseModel):
    """Default workspace/repository for a local directory (the key in ``Settings.path_settings``)."""

    workspace_id: int | None = None
    """Default workspace ID."""

    repository_id: int | None = None
    """Default repository ID."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        json_file=CONFIG_FILE,
        json_file_encoding="utf-8",
    )

    server_url: str = "http://localhost:8000/mcp/v1"
    """Server URL. Include prefix. Default: http://localhost:8000/mcp/v1"""

    token: SecretStr = SecretStr("Default")
    """Personal Access Token (PAT) generated on the REST API server"""

    path_settings: dict[str, PathSetting] = {}
    """
    Map [host path, PathSetting]. The host path is matched exactly against the path the agent sends.
    """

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
def get_settings() -> Settings:
    """
    Get default settings.
        - See ``get_settings_with_overrides`` to see how to get settings with overrides values.
    Returns:

    """
    return Settings()


def get_settings_with_overrides(
    server_url_override: str | None = None,
    token_override: SecretStr | str | None = None,
) -> Settings:
    """
    Get settings with overrides values. Any None value will be ignored.
        - This method does not change value of ``get_settings``
        - This method does not change default settings in config file.
    """

    fields_overrides = {}
    if server_url_override is not None:
        fields_overrides["server_url"] = server_url_override
    if token_override is not None:
        fields_overrides["token"] = (
            token_override if isinstance(token_override, SecretStr) else SecretStr(token_override)
        )

    # Any unprovided fields will be read from config file
    return Settings(**fields_overrides)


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
