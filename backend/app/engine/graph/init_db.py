"""Neo4j database initialization and schema constraint management."""

import logging
from neomodel import db

logger = logging.getLogger(__name__)

NEO4J_SCHEMA_STATEMENTS: list[str] = [
    # Unique constraints
    "CREATE CONSTRAINT node_uid_unique IF NOT EXISTS FOR (n:Node) REQUIRE n.uid IS UNIQUE",
    "CREATE CONSTRAINT file_uid_unique IF NOT EXISTS FOR (f:File) REQUIRE f.uid IS UNIQUE",
    "CREATE CONSTRAINT project_uid_unique IF NOT EXISTS FOR (p:Project) REQUIRE p.uid IS UNIQUE",
    "CREATE CONSTRAINT api_uid_unique IF NOT EXISTS FOR (a:Api) REQUIRE a.uid IS UNIQUE",
    # Performance indexes
    "CREATE INDEX node_file_uid_idx IF NOT EXISTS FOR (n:Node) ON (n.file_node_uid)",
    "CREATE INDEX node_name_idx IF NOT EXISTS FOR (n:Node) ON (n.name)",
    "CREATE INDEX project_status_idx IF NOT EXISTS FOR (p:Project) ON (p.status)",
    "CREATE INDEX project_project_id_idx IF NOT EXISTS FOR (p:Project) ON (p.project_id)",
    # Data migration: graphs written before ProjectNodeModel.status existed are in use.
    "MATCH (p:Project) WHERE p.status IS NULL SET p.status = 'in_use', p.project_id = p.uid",
]


def ensure_neo4j_schema() -> None:
    """Ensures required unique constraints and performance indexes exist in Neo4j.

    Executes idempotent Cypher statements to establish constraints on UID properties
    and secondary indexes for graph queries and traversals.
    """
    for stmt in NEO4J_SCHEMA_STATEMENTS:
        try:
            db.cypher_query(stmt)
        except Exception as exc:
            logger.warning(
                "Failed executing Neo4j schema statement '%s': %s",
                stmt,
                exc,
            )
    logger.info("Neo4j schema constraints and indexes verified.")
