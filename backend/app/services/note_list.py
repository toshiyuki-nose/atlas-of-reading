from sqlalchemy import text
from sqlalchemy.orm import Session


def fetch_notes(db: Session, user_id: int, theme_id: int | None = None) -> list[dict]:
    """Return each note once, including all of its owner's themes."""
    # 絞り込み用の関連と、表示する全テーマの関連を分ける。
    theme_filter = ""
    params = {"user_id": user_id}
    if theme_id is not None:
        theme_filter = """
            AND EXISTS (
                SELECT 1
                FROM note_themes AS matched
                JOIN themes AS selected ON selected.id = matched.theme_id
                WHERE matched.note_id = n.id
                  AND selected.id = :theme_id
                  AND selected.user_id = n.user_id
            )
        """
        params["theme_id"] = theme_id

    rows = db.execute(
        text(f"""
            SELECT n.id, n.user_id, n.book_id, n.location, n.title, n.content,
                   n.created_at, n.updated_at, b.title AS book_title,
                   t.id AS theme_id, t.name AS theme_name
            FROM notes AS n
            LEFT JOIN books AS b ON b.id = n.book_id AND b.user_id = n.user_id
            LEFT JOIN note_themes AS nt ON nt.note_id = n.id
            LEFT JOIN themes AS t ON t.id = nt.theme_id AND t.user_id = n.user_id
            WHERE n.user_id = :user_id
            {theme_filter}
            ORDER BY n.created_at DESC, n.id DESC, t.name, t.id
        """),
        params,
    ).mappings()

    items = []
    for row in rows:
        if not items or items[-1]["id"] != row["id"]:
            note = dict(row)
            del note["theme_id"], note["theme_name"]
            note["themes"] = []
            items.append(note)
        if row["theme_id"] is not None:
            items[-1]["themes"].append({"id": row["theme_id"], "name": row["theme_name"]})
    return items
