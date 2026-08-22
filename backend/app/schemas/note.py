from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class NoteCreate(BaseModel):
    book_id: Optional[int] = Field(default=None, ge=1)
    location: Optional[str] = Field(default=None, max_length=100)
    title: Optional[str] = Field(default=None, max_length=200)
    content: str = Field(min_length=1)

    # 1つのメモに複数テーマを紐づけられる
    theme_ids: list[int] = Field(default_factory=list)


class ThemeSummary(BaseModel):
    id: int
    name: str


class NoteResponse(BaseModel):
    id: int
    user_id: int
    book_id: Optional[int] = None
    location: Optional[str] = None
    title: Optional[str] = None
    content: str
    created_at: datetime
    updated_at: datetime
    themes: list[ThemeSummary] = []