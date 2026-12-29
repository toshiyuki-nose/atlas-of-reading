from fastapi import APIRouter, Depends

from app.deps import get_db

router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.get("/health/db")
def database_health(db=Depends(get_db)):
    environment = "sqlite-review" if db.get_bind().dialect.name == "sqlite" else "mysql-test"
    return {"status": "ok", "environment": environment}
