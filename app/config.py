import os
import secrets
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

    _database_url = os.environ.get("DATABASE_URL", "")
    if _database_url.startswith("postgres://"):
        _database_url = _database_url.replace("postgres://", "postgresql://", 1)
    if not _database_url:
        _database_url = "sqlite:///tps.db"
    SQLALCHEMY_DATABASE_URI = _database_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_size": 5,
        "max_overflow": 10,
        "pool_recycle": 300,
        "pool_pre_ping": True,
    }

    # Google OAuth
    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET")
    GOOGLE_REDIRECT_URI = os.environ.get(
        "GOOGLE_REDIRECT_URI", "https://app.cognitivevideos.com/tps/auth/callback"
    )

    # AWS Bedrock
    AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
    AWS_REGION = os.environ.get("AWS_REGION", "us-west-2")

    # Model IDs
    MODEL_FAST = os.environ.get("MODEL_FAST", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
    MODEL_SMART = os.environ.get("MODEL_SMART", "us.anthropic.claude-sonnet-4-6")

    # CognitiveVideos API for video generation
    CV_API_URL = os.environ.get("CV_API_URL", "https://app.cognitivevideos.com/api/v1")

    # Ninar.ai proxy for Local Discovery
    NINAR_API_URL = os.environ.get("NINAR_API_URL", "https://ninar.ai")

    # Redis
    REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

    # App prefix (for running behind /tps reverse proxy)
    APPLICATION_ROOT = os.environ.get("APPLICATION_ROOT", "/tps")

    # TPS branding
    BRAND_NAME = "The Perfume Shop"
    BRAND_PRIMARY_COLOR = "#E00034"
    BRAND_SECONDARY_COLOR = "#000000"
    BRAND_ACCENT_PINK = "#E26EB2"
    BRAND_ACCENT_BLUE = "#005293"
    BRAND_ACCENT_GREEN = "#008566"
    BRAND_ACCENT_YELLOW = "#F7E554"
    BRAND_ACCENT_PEACH = "#FFBAA3"
