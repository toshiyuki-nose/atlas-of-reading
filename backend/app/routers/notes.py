from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.deps import get_db
from app.schemas.note import NoteCreate

router = APIRouter(prefix="/notes", tags=["notes"])

DEFAULT_USER_ID = 1


@router.get("")
def list_notes(db: Session = Depends(get_db)):
    rows = db.execute(
        text(
            """
            SELECT
                n.id,
                n.user_id,
                n.book_id,
                n.location,
                n.title,
                n.content,
                n.created_at,
                n.updated_at,
                b.title AS book_title
            FROM notes AS n
            LEFT JOIN books AS b
                ON b.id = n.book_id
               AND b.user_id = n.user_id
            WHERE n.user_id = :user_id
            ORDER BY n.created_at DESC, n.id DESC
            """
        ),
        {"user_id": DEFAULT_USER_ID},
    ).mappings().all()

    return {"items": [dict(row) for row in rows]}


@router.post("", status_code=201)
def create_note(payload: NoteCreate, db: Session = Depends(get_db)):
    try:
        # 1. book_id が指定されている場合、
        #    その本が現在ユーザーの所有物か確認する
        if payload.book_id is not None:
            book_exists = db.execute(
                text(
                    """
                    SELECT 1
                    FROM books
                    WHERE id = :book_id
                      AND user_id = :user_id
                    """
                ),
                {
                    "book_id": payload.book_id,
                    "user_id": DEFAULT_USER_ID,
                },
            ).first()

            if book_exists is None:
                raise HTTPException(
                    status_code=404,
                    detail="Book not found.",
                )

        # 2. theme_ids の重複を除去する
        theme_ids = list(dict.fromkeys(payload.theme_ids))

        # 3. 指定されたテーマがすべて存在し、
        #    現在ユーザーのテーマであることを確認する
        if theme_ids:
            placeholders = ", ".join(
                f":theme_id_{index}"
                for index in range(len(theme_ids))
            )

            theme_params = {
                f"theme_id_{index}": theme_id
                for index, theme_id in enumerate(theme_ids)
            }
            theme_params["user_id"] = DEFAULT_USER_ID

            rows = db.execute(
                text(
                    f"""
                    SELECT id
                    FROM themes
                    WHERE user_id = :user_id
                      AND id IN ({placeholders})
                    """
                ),
                theme_params,
            ).all()

            existing_theme_ids = {row[0] for row in rows}
            missing_theme_ids = set(theme_ids) - existing_theme_ids

            if missing_theme_ids:
                raise HTTPException(
                    status_code=404,
                    detail={
                        "message": "One or more themes were not found.",
                        "theme_ids": sorted(missing_theme_ids),
                    },
                )

        # 4. notes にメモ本体を登録する
        result = db.execute(
            text(
                """
                INSERT INTO notes (
                    user_id,
                    book_id,
                    location,
                    title,
                    content
                )
                VALUES (
                    :user_id,
                    :book_id,
                    :location,
                    :title,
                    :content
                )
                """
            ),
            {
                "user_id": DEFAULT_USER_ID,
                "book_id": payload.book_id,
                "location": payload.location,
                "title": payload.title,
                "content": payload.content,
            },
        )

        note_id = result.lastrowid

        # 5. note_themes にテーマ紐づけを登録する
        for theme_id in theme_ids:
            db.execute(
                text(
                    """
                    INSERT INTO note_themes (
                        note_id,
                        theme_id
                    )
                    VALUES (
                        :note_id,
                        :theme_id
                    )
                    """
                ),
                {
                    "note_id": note_id,
                    "theme_id": theme_id,
                },
            )

        # 6. ここまで成功したら確定する
        db.commit()

        # 7. 作成したメモ本体を取得する
        note_row = db.execute(
            text(
                """
                SELECT
                    n.id,
                    n.user_id,
                    n.book_id,
                    n.location,
                    n.title,
                    n.content,
                    n.created_at,
                    n.updated_at,
                    b.title AS book_title
                FROM notes AS n
                LEFT JOIN books AS b
                    ON b.id = n.book_id
                   AND b.user_id = n.user_id
                WHERE n.id = :note_id
                  AND n.user_id = :user_id
                """
            ),
            {
                "note_id": note_id,
                "user_id": DEFAULT_USER_ID,
            },
        ).mappings().first()

        # 8. 紐づけたテーマ一覧を取得する
        theme_rows = db.execute(
            text(
                """
                SELECT
                    t.id,
                    t.name
                FROM themes AS t
                INNER JOIN note_themes AS nt
                    ON nt.theme_id = t.id
                WHERE nt.note_id = :note_id
                  AND t.user_id = :user_id
                ORDER BY t.name
                """
            ),
            {
                "note_id": note_id,
                "user_id": DEFAULT_USER_ID,
            },
        ).mappings().all()

        response = dict(note_row)
        response["themes"] = [dict(row) for row in theme_rows]

        return response

    except HTTPException:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="The note could not be created because of a data conflict.",
        )

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="An unexpected database error occurred.",
        )