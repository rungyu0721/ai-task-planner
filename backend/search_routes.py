"""第十一週：以關鍵字搜尋目標與任務（名稱或說明包含關鍵字）。"""
from fastapi import APIRouter, Query

from backend.routes import Database

router = APIRouter(prefix="/api", tags=["搜尋"])
LIMIT = 50


@router.get("/search")
def search(db: Database, q: str = Query(min_length=1, max_length=100, description="關鍵字，不分大小寫")):
    """回傳名稱或說明包含關鍵字的目標與任務（各最多 50 筆），任務附上所屬目標名稱。"""
    keyword = q.strip()
    if not keyword:
        return {"goals": [], "tasks": []}
    # LIKE 的 % 與 _ 是萬用字元，使用者輸入的要先跳脫，才會照字面搜尋。
    pattern = "%" + keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    goals = [dict(row) for row in db.execute(
        """SELECT * FROM goals
           WHERE title LIKE :p ESCAPE '\\' OR description LIKE :p ESCAPE '\\'
           ORDER BY id DESC LIMIT :limit""", {"p": pattern, "limit": LIMIT})]
    tasks = [dict(row) for row in db.execute(
        """SELECT tasks.*, goals.title AS goal_title FROM tasks JOIN goals ON goals.id = tasks.goal_id
           WHERE tasks.title LIKE :p ESCAPE '\\' OR tasks.description LIKE :p ESCAPE '\\'
           ORDER BY tasks.status = 'completed', tasks.due_date IS NULL, tasks.due_date, tasks.id
           LIMIT :limit""", {"p": pattern, "limit": LIMIT})]
    return {"goals": goals, "tasks": tasks}
