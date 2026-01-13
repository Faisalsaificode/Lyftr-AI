import os
from functools import lru_cache

class Settings:
    def __init__(self):
        self.database_url = os.getenv("DATABASE_URL", "sqlite:////data/app.db")
        self.log_level = os.getenv("LOG_LEVEL", "INFO").upper()
        self.webhook_secret = os.getenv("WEBHOOK_SECRET", "")
    @property
    def db_path(self) -> str:
        
        if self.database_url.startswith("sqlite:///"):
            return self.database_url.replace("sqlite:///", "")
        return "/data/app.db"
    def is_webhook_secret_set(self) -> bool:
        return bool(self.webhook_secret and self.webhook_secret.strip())
@lru_cache()
def get_settings() -> Settings:
    return Settings()
