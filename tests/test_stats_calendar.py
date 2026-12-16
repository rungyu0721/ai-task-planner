"""第九、十週：任務連結、統計資料與行事曆匯出。"""
from datetime import date, timedelta
import sqlite3
import unittest

from backend.database import connect, initialize
from tests import test_api

TODAY = date.today()
d = lambda days: (TODAY + timedelta(days=days)).isoformat()


class Base(unittest.TestCase):
    # 借用 ApiTests 的啟動伺服器與送出請求工具，但不重複執行它的測試。
    setUp = test_api.ApiTests.setUp
    request = test_api.ApiTests.request
    create_goal = test_api.ApiTests.create_goal


class LinkTests(Base):
    def test_task_link(self):
        goal = self.create_goal()
        path = f'/api/goals/{goal["id"]}/tasks'
        status, task = self.request(path, {"title": "練習題", "link": " https://example.com/quiz?a=1 "})
        self.assertEqual(status, 201)
        self.assertEqual(task["link"], "https://example.com/quiz?a=1")
        for link in ("javascript:alert(1)", "example.com", "ftp://x.y", "https://a b"):
            with self.subTest(link=link):
                self.assertEqual(self.request(path, {"title": "x", "link": link})[0], 422)
        cleared = self.request(f'/api/tasks/{task["id"]}', {"link": None}, "PATCH")[1]
        self.assertIsNone(cleared["link"])

    def test_old_database_gets_link_column(self):
        connection = sqlite3.connect(self.db_path)
        connection.execute("ALTER TABLE tasks DROP COLUMN link")  # 模擬第八週以前的資料庫
        connection.close()
        initialize(self.db_path)
        connection = connect(self.db_path)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
        connection.close()
        self.assertIn("link", columns)


class StatsTests(Base):
    def add(self, goal, title, due=None, status=None, priority="medium"):
        task = self.request(f'/api/goals/{goal["id"]}/tasks',
                            {"title": title, "due_date": due, "priority": priority})[1]
        if status:
            task = self.request(f'/api/tasks/{task["id"]}', {"status": status}, "PATCH")[1]
        return task

    def test_empty_stats(self):
        status, stats = self.request("/api/stats")
        self.assertEqual(status, 200)
        self.assertEqual((stats["total"], stats["completion_rate"], stats["goal_count"]), (0, 0, 0))
        self.assertEqual(len(stats["weekly"]), 6)

    def test_counts_and_lists(self):
        study, trip = self.create_goal("讀書"), self.create_goal("旅行")
        self.add(study, "逾期", d(-2))
        self.add(study, "今天低", d(0), priority="low")
        self.add(study, "今天高", d(0), priority="high")
        self.add(study, "下週以後", d(10), "in_progress")
        self.add(study, "完成", d(-1), "completed")
        self.add(trip, "三天後", d(3))
        self.add(trip, "沒有日期", None, "completed")
        archived = self.create_goal("封存")
        self.add(archived, "不算", d(-5))
        self.request(f'/api/goals/{archived["id"]}', {"status": "archived"}, "PATCH")

        stats = self.request(f"/api/stats?today={TODAY}")[1]
        self.assertEqual((stats["total"], stats["completed"], stats["in_progress"], stats["todo"]), (7, 2, 1, 4))
        self.assertEqual((stats["overdue"], stats["due_today"], stats["completion_rate"]), (1, 2, 29))
        self.assertEqual(stats["goal_count"], 2)
        self.assertEqual(stats["completed_this_week"], 2)
        self.assertEqual(stats["weekly"][-1]["start"], (TODAY - timedelta(days=TODAY.weekday())).isoformat())
        # 近期任務：未完成、7 天內到期（含逾期），依日期再依優先級排序。
        self.assertEqual([t["title"] for t in stats["upcoming"]], ["逾期", "今天高", "今天低", "三天後"])
        self.assertEqual(stats["upcoming"][-1]["goal_title"], "旅行")
        self.assertEqual([(t["title"], t["reason"]) for t in stats["attention"]], [("逾期", "overdue")])
        progress = {g["title"]: (g["completed"], g["total"], g["overdue"], g["percent"]) for g in stats["goals"]}
        self.assertEqual(progress, {"讀書": (1, 5, 1, 20), "旅行": (1, 2, 0, 50)})

        only = self.request(f'/api/stats?today={TODAY}&goal_id={trip["id"]}')[1]
        self.assertEqual((only["total"], only["overdue"], len(only["goals"])), (2, 0, 1))
        self.assertEqual(self.request("/api/stats?goal_id=999")[0], 404)
        self.assertEqual(self.request("/api/stats?today=bad")[0], 422)

    def test_stale_in_progress_task(self):
        goal = self.create_goal()
        task = self.add(goal, "很久沒動", None, "in_progress")
        self.add(goal, "剛更新", None, "in_progress")
        connection = connect(self.db_path)
        with connection:
            connection.execute("UPDATE tasks SET updated_at = '2020-01-01T00:00:00+00:00' WHERE id = ?", (task["id"],))
        connection.close()
        attention = self.request("/api/stats")[1]["attention"]
        self.assertEqual([(t["title"], t["reason"]) for t in attention], [("很久沒動", "stale")])


class CalendarTests(Base):
    def test_export_ics(self):
        goal = self.create_goal("期末, 報告")
        path = f'/api/goals/{goal["id"]}/tasks'
        self.request(path, {"title": "寫報告; 第一章", "due_date": "2026-12-20", "description": "第一行\n第二行",
                            "estimated_minutes": 90, "link": "https://example.com/a"})
        self.request(path, {"title": "沒有日期"})
        done = self.request(path, {"title": "已完成", "due_date": "2026-12-21"})[1]
        self.request(f'/api/tasks/{done["id"]}', {"status": "completed"}, "PATCH")
        self.request(path, {"title": "很長的任務名稱" * 10, "due_date": "2026-12-22"})

        status, body = self.request(f'/api/goals/{goal["id"]}/calendar.ics')
        self.assertEqual(status, 200)
        text = body.decode()
        self.assertEqual(text.count("BEGIN:VEVENT"), 2)  # 沒有日期與已完成的任務不匯出
        self.assertIn("DTSTART;VALUE=DATE:20261220", text)
        self.assertIn("DTEND;VALUE=DATE:20261221", text)
        self.assertIn("SUMMARY:寫報告\\; 第一章", text)
        self.assertIn("X-WR-CALNAME:期末\\, 報告", text)
        self.assertIn("URL:https://example.com/a", text)
        lines = text.split("\r\n")
        self.assertTrue(all(len(line.encode()) <= 75 for line in lines))
        unfolded = text.replace("\r\n ", "")
        self.assertIn("SUMMARY:" + "很長的任務名稱" * 10, unfolded)
        self.assertIn("第一行\\n第二行", unfolded)
        self.assertEqual(self.request("/api/goals/999/calendar.ics")[0], 404)


if __name__ == "__main__":
    unittest.main()
