"""第七、八週：AI 拆解目標（自動切換備用模型），以及確認後一次儲存目標與任務。"""
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from backend.ai_planner import MODEL_NAMES, AiUnavailable, generate_plan
from backend.routes import Database, find_goal
from backend.schemas import GoalCreate, GoalRead, PlanPreview, PlanSave, TaskCreate

router = APIRouter(prefix="/api/ai", tags=["AI"])


@router.post("/plan", response_model=PlanPreview)
def create_plan(body: GoalCreate, request: Request):
    """請 AI 把目標拆成任務草稿；只回傳草稿，不會寫入資料庫。"""
    try:
        plan, model = generate_plan(request.app.state.generate, body.title, body.description,
                                    body.target_date, body.weekly_hours)
    except AiUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    tasks = [TaskCreate(**task.model_dump(), sort_order=index) for index, task in enumerate(plan.tasks)]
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
                sort_order, source, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'ai', ?, ?)""",
            [(goal_id, task.title, task.description, task.priority,
              task.due_date.isoformat() if task.due_date else None,
              task.estimated_minutes, index, now, now) for index, task in enumerate(body.tasks)],
        )
    return find_goal(db, goal_id)
