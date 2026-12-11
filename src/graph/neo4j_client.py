
from pathlib import Path

from dotenv import dotenv_values
from neo4j import GraphDatabase


class Neo4jClient:
    """Manage connections and queries to the Neo4j database."""

    def __init__(self):
        # Locate the project root
        project_root = Path(__file__).resolve().parents[2]

        # Load local configuration
        config = dotenv_values(project_root / ".env")

        self.uri = config.get("NEO4J_URI")
        self.username = config.get("NEO4J_USERNAME")
        self.password = config.get("NEO4J_PASSWORD")
        self.database = config.get("NEO4J_DATABASE") or "neo4j"

        self.driver = None

        if not all([self.uri, self.username, self.password]):
            raise ValueError("Missing Neo4j configuration")

    def connect(self):
        """Initialize and verify the database connection."""

        if self.driver is not None:
            return

        driver = GraphDatabase.driver(
            self.uri,
            auth=(self.username, self.password)
        )

        try:
            driver.verify_connectivity()
        except Exception:
            driver.close()
            raise

        self.driver = driver

    def query(self, cypher, parameters=None):
        """Execute a parameterized Cypher query."""

        if self.driver is None:
            raise RuntimeError("Neo4j connection is not initialized")

        with self.driver.session(database=self.database) as session:
            result = session.run(cypher, parameters or {})
            return [record.data() for record in result]

    def execute_write(self, callback, *args, **kwargs):
        """Execute a managed atomic write transaction."""

        if self.driver is None:
            raise RuntimeError(
                "Neo4j connection is not initialized"
            )

        with self.driver.session(
            database=self.database
        ) as session:

            return session.execute_write(
                callback,
                *args,
                **kwargs
            )

    def close(self):
        """Close the database connection."""

        if self.driver is not None:
            self.driver.close()
            self.driver = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
