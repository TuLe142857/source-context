from dataclasses import dataclass

from source_context_mcp.core.api_client import ApiClient
from source_context_mcp.core.settings import Settings


@dataclass
class AppContext:
    api_client: ApiClient
    settings: Settings
