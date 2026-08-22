from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class BookCreate(BaseModel):
    title: str
    subtitle: Optional[str] = None
    isbn: Optional[str] = None
    language: Optional[str] = None
    published_year: Optional[int] = None
    category: Optional[str] = None


class BookResponse(BaseModel):
    id: int
    user_id: int
    title: str
    subtitle: Optional[str] = None
    isbn: Optional[str] = None
    language: Optional[str] = None
    published_year: Optional[int] = None
    category: Optional[str] = None
    created_at: datetime
    updated_at: datetime