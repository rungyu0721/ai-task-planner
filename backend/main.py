import os
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from backend.ai_planner import Generate, ModelCooldown, gemini_generator
from backend.ai_routes import router as ai_router
from backend.calendar_routes import router as calendar_router
from backend.search_routes import router as search_router
from backend.stats_routes import router as stats_router
from backend.database import DEFAULT_DB_PATH, initialize
from backend.routes import router

def create_app(db_path: Path = DEFAULT_DB_PATH, generate: Generate | None = None) -> FastAPI:
    """generate 是呼叫 AI 的函式；未指定時使用 Gemini，測試時可傳入假的函式。"""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        initialize(app.state.db_path)
        yield

    application = FastAPI(title="AI 智慧任務規劃與管理系統", lifespan=lifespan)
    application.state.db_path = Path(db_path)
    application.state.generate = generate or gemini_generator()
    application.state.cooldown = ModelCooldown()
    application.include_router(router)
    application.include_router(ai_router)
    application.include_router(stats_router)
    application.include_router(calendar_router)
    application.include_router(search_router)
    application.add_api_route("/api/hello", hello, methods=["GET"])
    application.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @application.middleware("http")
    async def always_check_for_updates(request, call_next):
        """網頁檔案改過後，瀏覽器要拿新版，不能沿用快取的舊版 JS / CSS。
        no-cache 不是不快取：檔案沒變時伺服器回 304，一樣很快。"""
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
        return response
    application.add_api_route("/", index, methods=["GET"], response_class=FileResponse)
    return application

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def hello():
    """測試用 API：確認後端有正常運作。"""
    return {"message": "Hello, AI 任務規劃系統！"}


def index():
    """首頁：回傳前端的 index.html。"""
    return FileResponse(FRONTEND_DIR / "index.html")


# 設定環境變數 TASK_PLANNER_DB 可改用其他資料庫（例如展示用的 demo.db），不影響平常的資料。
app = create_app(Path(os.environ["TASK_PLANNER_DB"]) if os.environ.get("TASK_PLANNER_DB") else DEFAULT_DB_PATH)
