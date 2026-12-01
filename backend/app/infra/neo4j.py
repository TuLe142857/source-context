"""Process-wide Neo4j driver, shared with neomodel."""

from neo4j import GraphDatabase
from neomodel import get_config

from app.core.config import settings

neo4j_driver = GraphDatabase.driver(
    f"bolt://{settings.neo4j.host}:{settings.neo4j.port}",
    auth=(settings.neo4j.user, settings.neo4j.password.get_secret_value()),
)

# neomodel keeps its connection in a ContextVar, so with a URL it would open a new
# driver (and connection pool) in every new context, e.g. on each request.
# The URL must be empty because neomodel prefers it over the driver.
_neomodel_config = get_config()
_neomodel_config.database_url = ""
_neomodel_config.driver = neo4j_driver
