from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas.theme import ThemeCreate
from app.services.note_list import fetch_notes

router = APIRouter(prefix="/themes", tags=["themes"])

DEFAULT_USER_ID = 1


@router.get("")
def list_themes(db: Session = Depends(get_db)):
    rows = db.execute(
        text(
            """
            SELECT
                id,
                user_id,
                name,
                description,
                color,
                created_at
            FROM themes
            WHERE user_id = :user_id
            ORDER BY created_at DESC
            """
        ),
        {"user_id": DEFAULT_USER_ID},
    ).mappings().all()

    return {"items": [dict(row) for row in rows]}


@router.post("")
def create_theme(payload: ThemeCreate, db: Session = Depends(get_db)):
    try:
        result = db.execute(
            text(
                """
                INSERT INTO themes (
                    user_id,
                    name,
                    description,
                    color
                )
                VALUES (
                    :user_id,
                    :name,
                    :description,
                    :color
                )
                """
            ),
            {
                "user_id": DEFAULT_USER_ID,
                "name": payload.name,
                "description": payload.description,
                "color": payload.color,
            },
        )

        theme_id = result.lastrowid

        row = db.execute(
            text(
                """
                SELECT
                    id,
                    user_id,
                    name,
                    description,
                    color,
                    created_at
                FROM themes
                WHERE id = :theme_id
                  AND user_id = :user_id
                """
            ),
            {"theme_id": theme_id, "user_id": DEFAULT_USER_ID},
        ).mappings().first()

        response = dict(row)
        db.commit()
        return response

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Data conflict.") from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Database error.") from exc
    
@router.get("/{theme_id}/notes")
def list_notes_by_theme(
    theme_id: int,
    db: Session = Depends(get_db),
):
    # 1. 指定されたテーマが存在し、
    #    現在のユーザーに属しているか確認する
    theme_row = db.execute(
        text(
            """
            SELECT
                id,
                name,
                description,
                color,
                created_at
            FROM themes
            WHERE id = :theme_id
              AND user_id = :user_id
            """
        ),
        {
            "theme_id": theme_id,
            "user_id": DEFAULT_USER_ID,
        },
    ).mappings().first()

    if theme_row is None:
        raise HTTPException(
            status_code=404,
            detail="Theme not found.",
        )

    return {
        "theme": dict(theme_row),
        "items": fetch_notes(db, DEFAULT_USER_ID, theme_id),
    }
