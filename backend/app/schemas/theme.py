from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class ThemeCreate(BaseModel):
    name: str
    description: Optional[str] = None
    color: Optional[str] = None


class ThemeResponse(BaseModel):
    id: int
    user_id: int
    name: str
    description: Optional[str] = None
    color: Optional[str] = None
    created_at: datetime