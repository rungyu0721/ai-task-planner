"""第九、十週：首頁統計卡片與進度分析圖表所需的統計資料。"""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Query

from backend.routes import Database, find_goal

router = APIRouter(prefix="/api", tags=["統計"])

PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}
WEEKS = 6          # 每週完成數顯示最近幾週
STALE_DAYS = 7     # 進行中超過幾天沒更新，列為需要注意


@router.get("/stats")
def get_stats(db: Database,
              today: date | None = Query(None, description="使用者當地的今天日期；未提供時使用伺服器日期"),
              goal_id: int | None = Query(None, ge=1, description="只統計某個目標")):
    """統計任務數量、完成率、逾期與近期到期的任務、最近幾週的完成數與各目標進度。
    封存的目標不列入統計。"""
    today = today or date.today()
    if goal_id:
        find_goal(db, goal_id)
        goals = [dict(row) for row in db.execute("SELECT * FROM goals WHERE id = ?", (goal_id,))]
    else:
        goals = [dict(row) for row in db.execute(
            "SELECT * FROM goals WHERE status != 'archived' ORDER BY id DESC")]
    titles = {goal["id"]: goal["title"] for goal in goals}
    tasks = [dict(row, goal_title=titles[row["goal_id"]]) for row in db.execute(
        "SELECT * FROM tasks ORDER BY sort_order, id") if row["goal_id"] in titles]

    def due(task):
        return date.fromisoformat(task["due_date"]) if task["due_date"] else None

    def done_on(task):
        # 完成時間以 UTC 儲存，換成伺服器所在時區的日期再分週。
        return datetime.fromisoformat(task["completed_at"]).astimezone().date()

    open_tasks = [task for task in tasks if task["status"] != "completed"]
    completed = [task for task in tasks if task["status"] == "completed" and task["completed_at"]]
    overdue = [task for task in open_tasks if due(task) and due(task) < today]
    week_end = today + timedelta(days=6)
    upcoming = sorted((task for task in open_tasks if due(task) and due(task) <= week_end),
                      key=lambda task: (task["due_date"], PRIORITY_RANK[task["priority"]], task["id"]))

    # 每週從星期一開始，最後一週是今天所在的這一週。
    this_monday = today - timedelta(days=today.weekday())
    weekly = []
    for offset in range(WEEKS - 1, -1, -1):
        start = this_monday - timedelta(weeks=offset)
        count = sum(1 for task in completed if start <= done_on(task) < start + timedelta(days=7))
        weekly.append({"start": start, "end": start + timedelta(days=6), "completed": count})

    stale_before = datetime.combine(today - timedelta(days=STALE_DAYS), datetime.min.time(), timezone.utc)
    attention = [dict(task, reason="overdue") for task in overdue] + [
        dict(task, reason="stale") for task in open_tasks
        if task["status"] == "in_progress" and task not in overdue
        and datetime.fromisoformat(task["updated_at"]) < stale_before]

    total = len(tasks)
    return {
        "today": today,
        "goal_count": sum(1 for goal in goals if goal["status"] == "active"),
        "total": total,
        "completed": total - len(open_tasks),
        "in_progress": sum(1 for task in open_tasks if task["status"] == "in_progress"),
        "todo": sum(1 for task in open_tasks if task["status"] == "todo"),
        "overdue": len(overdue),
        "due_today": sum(1 for task in open_tasks if due(task) == today),
        "completion_rate": round((total - len(open_tasks)) / total * 100) if total else 0,
        "completed_this_week": weekly[-1]["completed"],
        "completed_last_week": weekly[-2]["completed"],
        "weekly": weekly,
        "goals": [goal_progress(goal, [task for task in tasks if task["goal_id"] == goal["id"]], today)
                  for goal in goals],
        "upcoming": upcoming,
        "attention": attention,
    }


def goal_progress(goal, tasks, today):
    done = sum(1 for task in tasks if task["status"] == "completed")
    late = sum(1 for task in tasks if task["status"] != "completed" and task["due_date"]
               and date.fromisoformat(task["due_date"]) < today)
    return {"id": goal["id"], "title": goal["title"], "status": goal["status"],
            "target_date": goal["target_date"], "total": len(tasks), "completed": done,
            "overdue": late, "percent": round(done / len(tasks) * 100) if tasks else 0}
