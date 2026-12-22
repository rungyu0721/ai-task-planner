"""第十二週：建立展示用資料庫，讓 Demo 時每個畫面都有資料，且不影響平常使用的資料。

日期都以「今天」為基準產生，所以任何一天執行，都會有逾期、今天到期、本週完成等情況。

執行方式：
  python scripts/seed_demo.py                 # 建立 backend/data/demo.db（已存在會重建）
  $env:TASK_PLANNER_DB = "backend/data/demo.db"; uvicorn backend.main:app --reload
"""
import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys
from urllib.parse import quote_plus

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.database import DEFAULT_DB_PATH, connect, initialize  # noqa: E402

DEMO_DB = DEFAULT_DB_PATH.parent / "demo.db"


def search(query):
    return f"https://www.google.com/search?q={quote_plus(query)}"


# (目標, 說明, 幾天後到期, 每週時數, 狀態, AI 規劃說明, 任務清單)
# 任務：(名稱, 優先級, 截止日（相對今天）, 預估分鐘, 狀態, 幾天前完成, 連結)
GOALS = [
    ("準備多益考試 800 分", "目前約 650 分，聽力比較弱", 24, 6, "active",
     "先用模擬測驗找出弱點，再分別加強聽力與閱讀，最後兩次全真模考衝刺。", [
         ("完成一回完整模擬測驗", "high", -12, 120, "completed", 12, search("多益 模擬測驗 免費")),
         ("檢討錯題並整理弱點", "high", -9, 90, "completed", 9, None),
         ("背多益高頻單字 300 個", "medium", -3, 180, "in_progress", None, search("多益 高頻單字 300")),
         ("聽力 Part 2 應答練習", "high", 0, 60, "todo", None, search("多益 Part 2 聽力練習題")),
         ("閱讀 Part 7 限時練習", "medium", 2, 90, "todo", None, search("多益 Part 7 閱讀練習")),
         ("第二回全真模擬考", "high", 10, 120, "todo", None, search("多益 全真模擬試題")),
         ("報名多益考試", "low", 5, 15, "todo", None, "https://www.toeic.com.tw/"),
     ]),
    ("完成資訊科技專題", "AI 智慧任務規劃與管理系統，期末要 Demo", 30, 10, "active",
     "依序完成功能、測試與文件，最後兩週準備簡報與展示。", [
         ("撰寫系統測試報告", "high", -1, 120, "todo", None, None),
         ("整理使用說明文件", "medium", 1, 90, "in_progress", None, None),
         ("製作期末簡報", "high", 6, 180, "todo", None, search("期末專題 簡報 架構")),
         ("錄製 Demo 影片", "medium", 9, 60, "todo", None, search("Windows 螢幕錄影 Clipchamp")),
         ("完成統計圖表", "high", -16, 240, "completed", 16, None),
         ("串接 Google 日曆", "medium", -6, 120, "completed", 5, search("Google Calendar 匯入 ics")),
         ("加入搜尋功能", "medium", -2, 90, "completed", 1, None),
     ]),
    ("每週運動三次", "改善體力，維持規律作息", None, 3, "active", None, [
         ("慢跑 30 分鐘", "medium", None, 30, "completed", 2, None),
         ("重量訓練入門", "low", 3, 45, "todo", None, search("新手 重量訓練 入門 影片")),
         ("規劃每週運動時間", "low", None, 20, "completed", 20, None),
     ]),
    ("學期初讀書計畫", "上學期的計畫，已經完成", -40, 5, "completed", None, [
         ("整理各科考試範圍", "medium", -55, 60, "completed", 35, None),
         ("排定讀書時間表", "medium", -50, 30, "completed", 33, None),
     ]),
]


def main():
    parser = argparse.ArgumentParser(description="建立展示用資料庫")
    parser.add_argument("--db", type=Path, default=DEMO_DB, help=f"資料庫位置（預設 {DEMO_DB}）")
    args = parser.parse_args()
    db_path = args.db.resolve()
    if db_path == DEFAULT_DB_PATH.resolve():
        raise SystemExit("為了保護平常的資料，請不要把展示資料寫進 task_planner.db。")
    db_path.unlink(missing_ok=True)
    initialize(db_path)

    today = date.today()
    now = datetime.now(timezone.utc)
    stamp = lambda days_ago: (now - timedelta(days=days_ago)).isoformat()
    day = lambda offset: (today + timedelta(days=offset)).isoformat() if offset is not None else None
    connection = connect(db_path)
    with connection:
        for title, description, target, hours, status, summary, tasks in GOALS:
            goal_id = connection.execute(
                """INSERT INTO goals (title, description, target_date, weekly_hours, ai_summary, status,
                                      created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (title, description, day(target), hours, summary, status, stamp(45), stamp(1)),
            ).lastrowid
            for order, (name, priority, due, minutes, task_status, done_ago, link) in enumerate(tasks):
                # 進行中的「整理使用說明文件」刻意設成 10 天沒更新，讓「需要注意的任務」有資料。
                updated = stamp(10) if name == "整理使用說明文件" else stamp(done_ago if done_ago is not None else 1)
                connection.execute(
                    """INSERT INTO tasks (goal_id, title, priority, due_date, estimated_minutes, sort_order,
                                          status, source, link, completed_at, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (goal_id, name, priority, day(due), minutes, order, task_status,
                     "ai" if summary else "manual", link,
                     stamp(done_ago) if done_ago is not None else None, stamp(40), updated),
                )
    connection.close()
    print(f"已建立展示資料庫：{db_path}")
    print("啟動方式（PowerShell）：")
    print(f'  $env:TASK_PLANNER_DB = "{db_path}"; uvicorn backend.main:app --reload')
    print("用完要回到平常的資料：關掉伺服器，執行  Remove-Item Env:TASK_PLANNER_DB  後再啟動。")


if __name__ == "__main__":
    main()
