import os
import logging

logger = logging.getLogger(__name__)

class Settings:
    def __init__(self):
        # Default to local sqlite db if no D1 settings are provided
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite://db.sqlite3")

        # Cloudflare D1 settings
        self.cf_account_id: str | None = os.getenv("CLOUDFLARE_ACCOUNT_ID")
        self.cf_api_token: str | None = os.getenv("CLOUDFLARE_API_TOKEN")
        
        # D1 database IDs
        self.prod_database_id: str = os.getenv("PROD_DATABASE_ID", "prod-veridevice")
        self.test_database_id: str = os.getenv("TEST_DATABASE_ID", "test-veridevice")

    @property
    def db_url(self) -> str:
        if self.cf_account_id and self.cf_api_token:
            db_id = self.prod_database_id
            if os.getenv("PYTEST_RUNNING"):
                db_id = self.test_database_id
            return f"d1://{self.cf_account_id}/{db_id}?token={self.cf_api_token}"
        return self.database_url


settings = Settings()
