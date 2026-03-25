from pathlib import Path
import os


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / os.getenv("DATA_DIR", "data")
SUBMISSIONS_DIR = DATA_DIR / "submissions"
INDEX_FILE = DATA_DIR / "index.json"
UPLOAD_TMP_DIR = DATA_DIR / "tmp"
CV_ARCHIVE_DIR = Path(os.getenv("CV_ARCHIVE_DIR", str(Path.home() / "Documents" / "CV_Submit")))

APP_NAME = os.getenv("APP_NAME", "CV Data Collector")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "15"))
ALLOWED_EXTENSIONS = {
    part.strip().lower()
    for part in os.getenv("ALLOWED_EXTENSIONS", "pdf,docx,txt,jpg,jpeg,png").split(",")
    if part.strip()
}


def ensure_data_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_TMP_DIR.mkdir(parents=True, exist_ok=True)
    CV_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
