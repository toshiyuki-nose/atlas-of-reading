from fastapi import FastAPI
from app.routers import books, health, notes, themes

app = FastAPI(title="Atlas of Reading")


@app.get("/")
def root():
    return {
        "app": "Atlas of Reading",
        "status": "running",
    }


app.include_router(health.router)
app.include_router(themes.router)
app.include_router(books.router)
app.include_router(notes.router)