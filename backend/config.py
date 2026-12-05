import os
import secrets

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _detect_database_url():
    """Detect database URL. Default to SQLite for portability."""
    db_url = os.getenv("DATABASE_URL", "")
    # If explicitly set to PostgreSQL, try it; fall back to SQLite
    if db_url.startswith("postgresql"):
        try:
            import psycopg2
            conn = psycopg2.connect(db_url)
            conn.close()
            return db_url
        except Exception:
            pass
    # Default / fallback: SQLite (portable, no server needed)
    db_path = os.path.join(os.path.dirname(__file__), "dse_math.db")
    sqlite_url = f"sqlite:///{db_path}"
    if db_url and db_url.startswith("sqlite"):
        return db_url
    return sqlite_url


class Config:
    """Application configuration loaded from environment variables."""

    DATABASE_URL = _detect_database_url()
    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # LLM settings (defaults; can be overridden via DB llm_settings table)
    LLM_API_URL = os.getenv(
        "LLM_API_URL",
        "https://api.deepseek.com/chat/completions",
    )
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")

    # Flask signing key. Login tokens do not depend on it; when unset a random per-process key is used.
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)

    # Accounts / login security
    AUTH_TOKEN_TTL_HOURS = int(os.getenv("AUTH_TOKEN_TTL_HOURS", "168"))  # login session lifetime (7 days)
    # Local testing only: sign this account in without a password (see /api/auth/dev-login). Never set it on a server.
    DEV_AUTO_LOGIN = os.getenv("DEV_AUTO_LOGIN", "").strip()
    LOGIN_MAX_FAILURES = int(os.getenv("LOGIN_MAX_FAILURES", "5"))       # consecutive failures before lock
    LOGIN_LOCK_MINUTES = int(os.getenv("LOGIN_LOCK_MINUTES", "15"))
    PASSWORD_MIN_LENGTH = 8

    # File upload settings
    # Overridable so tests / previews never write into the real uploads directory
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER") or os.path.join(os.path.dirname(__file__), "uploads")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
    ALLOWED_PDF_EXTENSIONS = {"pdf"}
    ALLOWED_MD_EXTENSIONS = {"md"}
    ALLOWED_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_PDF_EXTENSIONS | ALLOWED_MD_EXTENSIONS

    CORS_ORIGINS = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5000,http://localhost:5001,http://localhost:5173",
    ).split(",")

    # WeChat Mini Program
    WX_APPID = os.getenv("WX_APPID", "")
    WX_SECRET = os.getenv("WX_SECRET", "")
    # Off by default: unknown WeChat users are refused instead of getting an auto-created student account
    WX_AUTO_REGISTER = os.getenv("WX_AUTO_REGISTER", "").lower() in ("1", "true", "yes")
