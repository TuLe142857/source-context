from .routes import api_router
from .mcp import mcp_router
from .health import router as health_router

__all__ = ["api_router", "mcp_router", "health_router"]
