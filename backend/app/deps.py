from typing import Generator

from fastapi import HTTPException
from app.db import SessionLocal, engine


def get_db() -> Generator:
    if engine is None:
        raise HTTPException(503, "Database environment disabled")
    with SessionLocal() as db:
        try:
            db.connection()
        except Exception:
            raise HTTPException(503, "Database target unavailable") from None
        yield db
