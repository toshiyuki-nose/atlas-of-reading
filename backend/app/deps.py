from typing import Annotated, Generator

from fastapi import Header, HTTPException, Request
from app.db import SessionLocal, engine, environment


def get_db(
    request: Request,
    expected: Annotated[str | None, Header(
        alias="X-Atlas-Environment",
        description="Required for writes. Use the environment returned by GET /health/db.",
    )] = None,
) -> Generator:
    if engine is None:
        raise HTTPException(503, "Database environment disabled")
    if (request.method != "GET" or expected is not None) and expected != environment:
        raise HTTPException(412, "Database environment changed")
    with SessionLocal() as db:
        try:
            db.connection()
        except Exception:
            raise HTTPException(503, "Database target unavailable") from None
        yield db
