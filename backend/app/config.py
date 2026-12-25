"""CONTINENT TUNNEL — central configuration (owner-controlled, not editable from panel/bot)."""
from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    app_name: str = "CONTINENT TUNNEL"
    database_url: str = "postgresql+psycopg2://continent:change-me@localhost/continent"
    jwt_secret: str = "change-me-in-production-use-openssl-rand-hex-32"
    jwt_expire_minutes: int = 60  # session expires after 1h inactivity
    # Two independent terminal commands (owner-controlled, discreet names)
    cmd_a: str = "Continum"
    cmd_b: str = "ToScript"
    # License repo (discreet split, owner-editable, no obvious names)
    _r1: str = "https://raw.githubusercontent.com/codetechapp"
    _r2: str = "CONTINENT-TUNNEL"
    _r3: str = "main"
    @property
    def license_base(self) -> str:
        return f"{self._r1}/{self._r2}/{self._r3}"
    @property
    def runway_url(self) -> str:
        return f"{self.license_base}/module/runway.json"
    @property
    def manifest_url(self) -> str:
        return f"{self.license_base}/releases/manifest.json"
    @property
    def maintenance_url(self) -> str:
        return f"{self.license_base}/maintenance.json"
    timezone: str = "Africa/Douala"
    panel_domain: str = "panel.example.com"
    panel_port: int = 8443
    panel_path: str = "/"
    # Anti brute-force (progressive, daily reset Africa/Douala)
    brute_threshold: int = 5
    brute_delay_1: int = 5
    brute_delay_2: int = 15

    class Config:
        env_prefix = "CT_"

@lru_cache
def get_settings() -> Settings:
    return Settings()
