from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas.book import BookCreate

router = APIRouter(prefix="/books", tags=["books"])

DEFAULT_USER_ID = 1


@router.get("")
def list_books(db: Session = Depends(get_db)):
    rows = db.execute(
        text(
            """
            SELECT
                id,
                user_id,
                title,
                subtitle,
                isbn,
                language,
                published_year,
                category,
                created_at,
                updated_at
            FROM books
            WHERE user_id = :user_id
            ORDER BY created_at DESC
            """
        ),
        {"user_id": DEFAULT_USER_ID},
    ).mappings().all()

    return {"items": [dict(row) for row in rows]}


@router.post("")
def create_book(payload: BookCreate, db: Session = Depends(get_db)):
    try:
        result = db.execute(
            text(
                """
                INSERT INTO books (
                    user_id,
                    title,
                    subtitle,
                    isbn,
                    language,
                    published_year,
                    category
                )
                VALUES (
                    :user_id,
                    :title,
                    :subtitle,
                    :isbn,
                    :language,
                    :published_year,
                    :category
                )
                """
            ),
            {
                "user_id": DEFAULT_USER_ID,
                "title": payload.title,
                "subtitle": payload.subtitle,
                "isbn": payload.isbn,
                "language": payload.language,
                "published_year": payload.published_year,
                "category": payload.category,
            },
        )

        book_id = result.lastrowid

        row = db.execute(
            text(
                """
                SELECT
                    id,
                    user_id,
                    title,
                    subtitle,
                    isbn,
                    language,
                    published_year,
                    category,
                    created_at,
                    updated_at
                FROM books
                WHERE id = :book_id
                  AND user_id = :user_id
                """
            ),
            {"book_id": book_id, "user_id": DEFAULT_USER_ID},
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
