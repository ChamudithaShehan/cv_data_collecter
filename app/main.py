from __future__ import annotations

from fastapi import FastAPI

from app.api.routes import router
from app.config import APP_NAME, ensure_data_dirs


ensure_data_dirs()
app = FastAPI(title=APP_NAME)
app.include_router(router)
