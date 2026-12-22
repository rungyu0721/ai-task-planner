"""第十一週：關鍵字搜尋與目標狀態篩選。"""
import unittest

from tests import test_api


class SearchTests(unittest.TestCase):
    setUp = test_api.ApiTests.setUp
    request = test_api.ApiTests.request
    create_goal = test_api.ApiTests.create_goal

    def search(self, keyword):
        from urllib.parse import quote
        return self.request(f"/api/search?q={quote(keyword)}")

    def test_search_goals_and_tasks(self):
        python = self.create_goal("學會 Python")
        english = self.create_goal("準備多益")
        self.request(f'/api/goals/{english["id"]}', {"description": "每天練 python 聽力"}, "PATCH")
        tasks = f'/api/goals/{python["id"]}/tasks'
        self.request(tasks, {"title": "安裝 Python", "due_date": "2026-12-30"})
        done = self.request(tasks, {"title": "Python 迴圈練習", "due_date": "2026-12-20"})[1]
        self.request(f'/api/tasks/{done["id"]}', {"status": "completed"}, "PATCH")
        self.request(tasks, {"title": "背單字", "description": "用 Python 寫小程式抽考"})
        self.request(tasks, {"title": "無關的任務"})

        status, result = self.search("python")  # 不分大小寫，名稱或說明都算
        self.assertEqual(status, 200)
        self.assertEqual({goal["title"] for goal in result["goals"]}, {"學會 Python", "準備多益"})
        # 未完成的在前、有截止日的依日期排序，最後是已完成。
        self.assertEqual([task["title"] for task in result["tasks"]], ["安裝 Python", "背單字", "Python 迴圈練習"])
        self.assertEqual(result["tasks"][0]["goal_title"], "學會 Python")
        self.assertEqual(self.search("找不到的字")[1], {"goals": [], "tasks": []})

    def test_wildcards_are_literal(self):
        goal = self.create_goal("完成 100% 進度")
        self.request(f'/api/goals/{goal["id"]}/tasks', {"title": "a_b 任務"})
        self.request(f'/api/goals/{goal["id"]}/tasks', {"title": "axb 任務"})
        self.assertEqual([g["title"] for g in self.search("%")[1]["goals"]], ["完成 100% 進度"])
        self.assertEqual([t["title"] for t in self.search("a_b")[1]["tasks"]], ["a_b 任務"])

    def test_invalid_keyword(self):
        self.assertEqual(self.request("/api/search")[0], 422)
        self.assertEqual(self.request("/api/search?q=")[0], 422)
        self.assertEqual(self.search("x" * 101)[0], 422)
        self.assertEqual(self.search("   "), (200, {"goals": [], "tasks": []}))


if __name__ == "__main__":
    unittest.main()
