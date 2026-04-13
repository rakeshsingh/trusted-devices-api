import os
import logging

logger = logging.getLogger(__name__)

class Settings:
    def __init__(self):
        # Default to local sqlite db
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite://db.sqlite3")

    @property
    def db_url(self) -> str:
        return self.database_url

settings = Settings()
