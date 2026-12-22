"""第七、八週：AI 拆解目標（自動切換備用模型），以及確認後一次儲存目標與任務。"""
from datetime import datetime, timezone
from urllib.parse import quote_plus

from fastapi import APIRouter, HTTPException, Request

from backend.ai_planner import MODEL_NAMES, AiUnavailable, generate_plan
from backend.routes import Database, find_goal
from backend.schemas import GoalCreate, GoalRead, PlanPreview, PlanSave, TaskCreate

router = APIRouter(prefix="/api/ai", tags=["AI"])


def search_link(query: str) -> str | None:
    """把 AI 建議的搜尋關鍵字轉成 Google 搜尋連結（第十週）。
    AI 自己寫的網址常常不存在，搜尋連結則一定打得開。"""
    return f"https://www.google.com/search?q={quote_plus(query)}" if query else None


@router.post("/plan", response_model=PlanPreview)
def create_plan(body: GoalCreate, request: Request):
    """請 AI 把目標拆成任務草稿；只回傳草稿，不會寫入資料庫。"""
    try:
        plan, model = generate_plan(request.app.state.generate, body.title, body.description,
                                    body.target_date, body.weekly_hours,
                                    cooldown=request.app.state.cooldown)
    except AiUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    tasks = [TaskCreate(**task.model_dump(exclude={"search_query"}), sort_order=index,
                        link=search_link(task.search_query))
             for index, task in enumerate(plan.tasks)]
    return PlanPreview(summary=plan.summary, assumptions=plan.assumptions, tasks=tasks,
                       model=model, model_name=MODEL_NAMES[model])


@router.post("/save", response_model=GoalRead, status_code=201)
def save_plan(body: PlanSave, db: Database):
    """建立目標與所有任務；任一筆失敗就全部不儲存。任務順序依傳入的先後。"""
    now = datetime.now(timezone.utc).isoformat()
    goal = body.goal
    with db:
        cursor = db.execute(
            """INSERT INTO goals
               (title, description, target_date, weekly_hours, ai_summary, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (goal.title, goal.description, goal.target_date.isoformat() if goal.target_date else None,
             goal.weekly_hours, body.summary or None, now, now),
        )
        goal_id = cursor.lastrowid
        db.executemany(
            """INSERT INTO tasks
               (goal_id, title, description, priority, due_date, estimated_minutes,
                sort_order, link, source, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ai', ?, ?)""",
            [(goal_id, task.title, task.description, task.priority,
              task.due_date.isoformat() if task.due_date else None,
              task.estimated_minutes, index, task.link, now, now) for index, task in enumerate(body.tasks)],
        )
    return find_goal(db, goal_id)
