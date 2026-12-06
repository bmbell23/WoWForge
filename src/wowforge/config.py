from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    host: str = "0.0.0.0"
    port: int = 8019
    database_url: str = "sqlite:///./data/wowforge.db"
    enable_schedulers: bool = False
    # Disk cache for the proxied 3D viewer files (models, textures).
    model_cache_dir: str = "./data/modelcache"

    # Battle.net API (#2). Brandon creates the client at develop.battle.net and fills .env.
    bnet_client_id: str = ""
    bnet_client_secret: str = ""
    bnet_region: str = "us"


@lru_cache
def get_settings() -> Settings:
    return Settings()
