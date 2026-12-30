from fastapi import APIRouter, Depends

from app.db import environment
from app.deps import get_db

router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.get("/health/db")
def database_health(db=Depends(get_db)):
    return {"status": "ok", "environment": environment}
