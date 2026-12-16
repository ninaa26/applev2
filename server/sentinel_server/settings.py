"""Server settings from environment variables (or a .env file next to where you run it).

Everything machine-specific lives here, so moving from the team Mac to a real
server is: copy the database + media folder, set these variables, start.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            value = value.strip()
            if value[:1] in ('"', "'"):
                value = value[1:].partition(value[0])[0]
            else:
                value = re.split(r"(?:^|\s+)#", value, maxsplit=1)[0].strip()  # inline comment
            os.environ.setdefault(key.strip(), value)


def _lens(value: str) -> str | float:
    return "auto" if value.strip().lower() == "auto" else float(value)


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("SENTINEL_DATA_DIR", "data")))
    database_url: str = ""
    timezone: str = field(default_factory=lambda: os.environ.get("SENTINEL_TZ", "America/New_York"))
    detector: str = field(default_factory=lambda: os.environ.get("SENTINEL_DETECTOR", "baseline"))
    detector_model: str = field(default_factory=lambda: os.environ.get("SENTINEL_DETECTOR_MODEL", ""))  # yolo weights
    classifier: str = field(default_factory=lambda: os.environ.get("SENTINEL_CLASSIFIER", "none"))
    # Error reports (stage 17): set to a Sentry project's DSN to send errors there; empty sends nothing.
    sentry_dsn: str = field(default_factory=lambda: os.environ.get("SENTINEL_SENTRY_DSN", ""))
    # Spacing of the liner's printed grid; the baseline detector uses it to work out the image scale.
    grid_mm: float = field(default_factory=lambda: float(os.environ.get("SENTINEL_GRID_MM", "25")))
    # Lens distortion: "auto" (estimated from the liner grid) or a fixed k (0 = none, negative = barrel).
    lens_k: str | float = field(default_factory=lambda: _lens(os.environ.get("SENTINEL_LENS_K", "auto")))
    worker_poll_s: float = field(default_factory=lambda: float(os.environ.get("SENTINEL_WORKER_POLL_S", "3")))
    # A liner older than this raises a "card_old" event: glue dries, dust and scales build up, moths decay.
    # Largest photo accepted (the hub caps ESP32 photos at 4 MB; a Pi camera's full-size JPEG is a few MB).
    max_upload_mb: float = field(default_factory=lambda: float(os.environ.get("SENTINEL_MAX_UPLOAD_MB", "25")))
    liner_max_days: float = field(default_factory=lambda: float(os.environ.get("SENTINEL_LINER_MAX_DAYS", "28")))
    offline_after_h: float = field(default_factory=lambda: float(os.environ.get("SENTINEL_OFFLINE_AFTER_H", "12")))
    # A hub is always on and checks in every minute or so, so it is offline much sooner than a camera.
    hub_offline_after_min: float = field(default_factory=lambda: float(os.environ.get("SENTINEL_HUB_OFFLINE_AFTER_MIN", "30")))
    # Empty = the dashboard is open to anyone who can reach the port. Set it to ask for a password (any user name).
    dashboard_password: str = field(default_factory=lambda: os.environ.get("SENTINEL_DASHBOARD_PASSWORD", ""))
    # Email for invites and password resets. No host: nothing is sent; the page shows the link to pass on
    # yourself, and a copy of each message goes to data_dir/outbox/.
    smtp_host: str = field(default_factory=lambda: os.environ.get("SENTINEL_SMTP_HOST", ""))
    smtp_port: int = field(default_factory=lambda: int(os.environ.get("SENTINEL_SMTP_PORT", "587")))
    smtp_user: str = field(default_factory=lambda: os.environ.get("SENTINEL_SMTP_USER", ""))
    smtp_password: str = field(default_factory=lambda: os.environ.get("SENTINEL_SMTP_PASSWORD", ""))
    mail_from: str = field(default_factory=lambda: os.environ.get("SENTINEL_MAIL_FROM", ""))
    # The address people open the site at, for links in emails (e.g. https://applepi.example); empty: the
    # address the page that sent it was opened at.
    public_url: str = field(default_factory=lambda: os.environ.get("SENTINEL_PUBLIC_URL", "").rstrip("/"))

    def __post_init__(self):
        self.data_dir = self.data_dir.resolve()
        self.database_url = os.environ.get("SENTINEL_DATABASE_URL") or f"sqlite:///{self.data_dir / 'sentinel.db'}"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _load_dotenv()
        _settings = Settings()
        _settings.media_dir.mkdir(parents=True, exist_ok=True)
    return _settings


def reset_settings() -> None:
    """For tests: re-read the environment."""
    global _settings
    _settings = None
