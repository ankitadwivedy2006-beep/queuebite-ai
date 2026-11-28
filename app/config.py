import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BASE_DIR / "app"
DATABASE_DIR = BASE_DIR / "database"
SKILLS_DIR = APP_DIR / "skills"
FRONTEND_DIR = BASE_DIR / "frontend"

STUDENTS_SEED_FILE = DATABASE_DIR / "initial_students.json"
CANTEENS_SEED_FILE = DATABASE_DIR / "initial_canteens.json"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
GEMINI_TIMEOUT_SECONDS = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "10"))

APP_HOST = os.getenv("APP_HOST", "127.0.0.1").strip()
APP_PORT = int(os.getenv("APP_PORT", "8000"))
