import os
import json
import threading
from typing import List

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

DATA_FILE = os.path.join(os.path.dirname(__file__), "data.json")
LOCK = threading.Lock()


def _ensure_db():
    if not os.path.exists(DATA_FILE):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({"games": [], "next_id": 1}, f, ensure_ascii=False, indent=2)


def load_db():
    _ensure_db()
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_db(db):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


class GameIn(BaseModel):
    title: str
    platform: str
    release_year: int
    genres: List[str] = []


class GameOut(GameIn):
    id: int


app = FastAPI(
    title="Game Library API",
    description="Prosty CRUD na bazie JSON (gry wideo). Middleware: CORS + X-Process-Time + API-Key dla admina.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.middleware("http")
async def timing_header(request: Request, call_next):
    import time
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000.0
    response.headers["X-Process-Time"] = f"{duration_ms:.2f}ms"
    return response


API_KEY = os.getenv("API_KEY", "secret")


@app.middleware("http")
async def admin_guard(request: Request, call_next):
    if request.url.path.startswith("/admin/"):
        provided = request.headers.get("X-API-Key")
        if provided != API_KEY:
            return JSONResponse(status_code=401, content={"detail": "Unauthorized (missing/invalid X-API-Key)"})
    return await call_next(request)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/admin/secret")
def admin_secret():
    return {"ok": True, "msg": "Welcome, admin."}


@app.get("/games", response_model=List[GameOut])
def list_games():
    db = load_db()
    return db["games"]


@app.get("/games/{game_id}", response_model=GameOut)
def get_game(game_id: int):
    db = load_db()
    for g in db["games"]:
        if g["id"] == game_id:
            return g
    raise HTTPException(status_code=404, detail="Game not found")


@app.post("/games", response_model=GameOut, status_code=201)
def create_game(game: GameIn):
    with LOCK:
        db = load_db()
        new_id = int(db.get("next_id", 1))
        rec = {"id": new_id, **game.dict()}
        db["games"].append(rec)
        db["next_id"] = new_id + 1
        save_db(db)
        return rec


@app.put("/games/{game_id}", response_model=GameOut)
def update_game(game_id: int, game: GameIn):
    with LOCK:
        db = load_db()
        for i, g in enumerate(db["games"]):
            if g["id"] == game_id:
                updated = {"id": game_id, **game.dict()}
                db["games"][i] = updated
                save_db(db)
                return updated
    raise HTTPException(status_code=404, detail="Game not found")


@app.delete("/games/{game_id}", status_code=204)
def delete_game(game_id: int):
    with LOCK:
        db = load_db()
        for i, g in enumerate(db["games"]):
            if g["id"] == game_id:
                db["games"].pop(i)
                save_db(db)
                return
    raise HTTPException(status_code=404, detail="Game not found")
