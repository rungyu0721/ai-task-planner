"""第十週（老師建議）：把目標的任務匯出成行事曆檔（.ics），可匯入 Google 日曆。

每個有截止日期、尚未完成的任務會成為截止當天的全天活動。
"""
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import APIRouter, Response

from backend.routes import Database, Identifier, find_goal

router = APIRouter(prefix="/api", tags=["行事曆"])


@router.get("/goals/{goal_id}/calendar.ics", response_class=Response)
def export_calendar(goal_id: Identifier, db: Database):
    goal = find_goal(db, goal_id)
    tasks = db.execute(
        """SELECT * FROM tasks WHERE goal_id = ? AND due_date IS NOT NULL AND status != 'completed'
           ORDER BY due_date, sort_order, id""", (goal_id,)).fetchall()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AI Task Planner//ZH-TW",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{escape(goal['title'])}"]
    for task in tasks:
        day = date.fromisoformat(task["due_date"])
        details = [f"目標：{goal['title']}"]
        if task["description"]:
            details.append(task["description"])
        if task["estimated_minutes"]:
            details.append(f"預估 {task['estimated_minutes']} 分鐘")
        if task["link"]:
            details.append(f"開始任務：{task['link']}")
        lines += ["BEGIN:VEVENT", f"UID:task-{task['id']}@ai-task-planner", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{escape(task['title'])}", f"DESCRIPTION:{escape(chr(10).join(details))}"]
        if task["link"]:
            lines.append(f"URL:{task['link']}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    body = "\r\n".join(fold(line) for line in lines) + "\r\n"
    filename = quote(f"{goal['title']}.ics")
    return Response(body, media_type="text/calendar; charset=utf-8", headers={
        "Content-Disposition": f"attachment; filename=\"goal-{goal_id}.ics\"; filename*=UTF-8''{filename}"})


def escape(text: str) -> str:
    """行事曆格式中，反斜線、逗號、分號與換行需要跳脫。"""
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def fold(line: str) -> str:
    """行事曆格式每行最多 75 個位元組，過長要折行（續行以空白開頭），且不能切斷中文字。"""
    parts, current = [], ""
    for char in line:
        limit = 75 if not parts else 74  # 續行開頭的空白也算一個位元組
        if len((current + char).encode()) > limit:
            parts.append(current)
            current = ""
        current += char
    parts.append(current)
    return "\r\n ".join(parts)
