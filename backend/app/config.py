# Settings read from backend/.env (copy .env.example to start).
import os
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy.pool import NullPool

# Load backend/.env into the environment
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


# MySQL connection URL built from the MYSQL_* variables
def _mysql_url():
    user = os.getenv("MYSQL_USER", "root")
    password = quote_plus(os.getenv("MYSQL_PASSWORD", ""))
    host = os.getenv("MYSQL_HOST", "127.0.0.1")
    port = os.getenv("MYSQL_PORT", "3306")
    name = os.getenv("MYSQL_DATABASE", "ladol_meal_ticketing")
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


# DATABASE_URL (e.g. Supabase Postgres) wins over the MYSQL_* values.
# Supabase/Heroku style "postgres://" URLs are changed to "postgresql://" and SSL is required for them.
def database_url():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        return _mysql_url()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql") and "sslmode=" not in url and "@localhost" not in url and "@127.0.0.1" not in url:
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url


# Running as a Vercel serverless function?
ON_VERCEL = bool(os.getenv("VERCEL"))


# Everything Flask reads with app.config[...]
class Config:
    # ---- Server + database ----
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-secret-change-me"
    SQLALCHEMY_DATABASE_URI = database_url()
    # Serverless functions are short-lived: open a connection per request (NullPool) and let Supabase's
    # connection pooler share them. A normal server keeps a small pool.
    SQLALCHEMY_ENGINE_OPTIONS = ({"poolclass": NullPool}
                                 if ON_VERCEL else {"pool_pre_ping": True, "pool_recycle": 280})
    if SQLALCHEMY_DATABASE_URI.startswith("postgresql"):
        # Supabase's connection pooler hands each query to any server connection, so the driver must not
        # keep prepared statements between queries
        SQLALCHEMY_ENGINE_OPTIONS = {**SQLALCHEMY_ENGINE_OPTIONS, "connect_args": {"prepare_threshold": None}}
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = ON_VERCEL or os.getenv("SESSION_COOKIE_SECURE", "0") == "1"  # cookie only over HTTPS
    # ---- Clock: canteen dates/times use Lagos time, even though Vercel's servers run on UTC ----
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Africa/Lagos")
    # ---- Frontend address allowed to call the API ----
    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
    # ---- First Administrator account (created by `flask --app run seed`) ----
    ADMIN_EMPLOYEE_NO = os.getenv("ADMIN_EMPLOYEE_NO", "ADMIN").strip().upper()
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
    # ---- Uploads ----
    # meal photos are stored in the database (meal_photos table); this folder is only read for photos
    # uploaded before that change. Served at /api/uploads/meals/<name>
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER") or os.path.join(os.path.dirname(__file__), "..", "uploads")
    MAX_UPLOAD_MB = 4  # Vercel refuses request bodies over 4.5 MB
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    # ---- Login lockout ----
    LOGIN_MAX_ATTEMPTS = int(os.getenv("LOGIN_MAX_ATTEMPTS", "3"))  # wrong passwords before a lockout
    LOGIN_LOCK_MINUTES = int(os.getenv("LOGIN_LOCK_MINUTES", "5"))
