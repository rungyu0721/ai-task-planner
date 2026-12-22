"""第十一週：瀏覽器端對端測試，用真的瀏覽器（Microsoft Edge）操作網頁，驗證完整使用流程。

AI 以假的函式代替，不呼叫 Gemini；每個測試使用獨立的臨時資料庫。
需要另外安裝 Playwright（見 requirements-dev.txt），沒有安裝時會自動略過：
  pip install -r requirements-dev.txt
  python -m unittest tests.e2e_browser -v
"""
from datetime import date, timedelta
import json
import logging
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import parse_qs, urlparse

from backend.ai_planner import MODELS, ModelError
from tests import test_api

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # 沒有安裝 Playwright
    sync_playwright = None

d = lambda days: (date.today() + timedelta(days=days)).isoformat()
BUSY = ModelError("503 UNAVAILABLE", retryable=True)


def ai_reply(prefix="第一版"):
    tasks = [{"title": f"{prefix}任務{i}", "description": f"說明{i}", "priority": priority,
              "due_date": d(i * 3), "estimated_minutes": 60 * i,
              "search_query": "多益 聽力練習" if i == 1 else ""}
             for i, priority in zip(range(1, 5), ["high", "high", "medium", "low"])]
    return json.dumps({"summary": f"{prefix}：先打基礎再衝刺", "assumptions": ["每天晚上有空"], "tasks": tasks},
                      ensure_ascii=False)


class FakeAi:
    """依序取出預先放入的回應；沒有時回傳正常的草稿。"""

    def __init__(self):
        self.queue, self.models = [], []

    def __call__(self, model, prompt):
        self.models.append(model)
        item = self.queue.pop(0) if self.queue else ai_reply()
        if isinstance(item, Exception):
            raise item
        return item


@unittest.skipIf(sync_playwright is None, "未安裝 Playwright，略過瀏覽器測試")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.WARNING)
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(channel="msedge")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        logging.disable(logging.NOTSET)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db_path = Path(temp.name) / "e2e.db"
        self.ai = FakeAi()
        server = test_api.running_app(self.db_path, self.ai)
        self.base = server.__enter__()
        self.addCleanup(server.__exit__, None, None, None)
        context = self.browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
        self.addCleanup(context.close)
        self.page = context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("dialog", lambda dialog: dialog.accept())  # 刪除、放棄草稿等確認視窗一律按確定
        self.addCleanup(lambda: self.assertEqual(self.errors, [], "網頁發生 JavaScript 錯誤"))

    def open(self, page):
        self.page.goto(f"{self.base}/static/pages/{page}")

    def api(self, method, path, body=None):
        return getattr(self.page.request, method)(f"{self.base}/api{path}", data=body).json()

    def add_task(self, goal, title, due=None, status=None, priority="medium", link=None):
        task = self.api("post", f'/goals/{goal["id"]}/tasks',
                        {"title": title, "due_date": due, "priority": priority, "link": link})
        if status:
            task = self.api("patch", f'/tasks/{task["id"]}', {"status": status})
        return task

    def test_manual_goal_and_task_management(self):
        page = self.page
        self.open("goals.html")
        expect(page.get_by_text("還沒有任何目標")).to_be_visible()
        self.open("new-goal.html")
        page.get_by_role("button", name="不用 AI，手動建立").click()
        expect(page.get_by_text("請輸入目標名稱")).to_be_visible()
        page.fill("#goal-title", "<b>期末專題</b>")
        page.fill("#goal-date", d(20))
        page.get_by_role("button", name="不用 AI，手動建立").click()
        page.wait_for_url("**/goal-detail.html?id=*")
        expect(page.locator("#goal-title")).to_have_text("<b>期末專題</b>")  # 使用者輸入不會被當成 HTML
        for name in ("任務A", "任務B"):
            page.get_by_role("button", name="＋ 新增任務").click()
            page.fill("#task-title", name)
            page.locator("#task-dialog").get_by_role("button", name="儲存").click()
            expect(page.locator(".tp-task", has_text=name)).to_be_visible()
        page.get_by_role("button", name="標記完成：任務A").click()
        expect(page.locator("#goal-progress")).to_have_text("1 / 2 · 50%")
        page.locator(".tp-task", has_text="任務B").get_by_role("button", name="編輯").click()
        page.fill("#task-title", "任務B改")
        page.select_option("#task-status", "in_progress")
        page.locator("#task-dialog").get_by_role("button", name="儲存").click()
        expect(page.locator(".tp-task", has_text="任務B改").locator(".tp-chip")).to_have_text("進行中")
        page.reload()
        expect(page.locator("#goal-progress")).to_have_text("1 / 2 · 50%")  # 重新整理後資料仍在
        page.locator(".tp-task", has_text="任務B改").get_by_role("button", name="刪除").click()
        expect(page.locator(".tp-task")).to_have_count(1)
        page.get_by_role("button", name="刪除目標").click()
        page.wait_for_url("**/goals.html")
        expect(page.get_by_text("還沒有任何目標")).to_be_visible()

    def test_overdue_filter_sort_and_keyword(self):
        page = self.page
        goal = self.api("post", "/goals", {"title": "期末專題"})
        self.add_task(goal, "沒有截止日")
        self.add_task(goal, "已逾期任務", d(-5), priority="low")
        self.add_task(goal, "今天到期任務", d(0))
        self.add_task(goal, "明天到期任務", d(1), priority="high")
        self.add_task(goal, "逾期但已完成", d(-9), "completed", "high")
        self.open(f'goal-detail.html?id={goal["id"]}')
        expect(page.locator(".tp-task--overdue")).to_have_count(1)
        expect(page.locator(".tp-task", has_text="已逾期任務")).to_contain_text("逾期 5 天")
        expect(page.locator(".tp-task", has_text="今天到期任務")).to_contain_text("今天到期")
        page.locator('[data-filter="overdue"]').click()
        expect(page.locator(".tp-task")).to_have_count(1)
        page.locator('[data-filter="all"]').click()
        page.select_option("#task-sort", "due")
        expect(page.locator(".tp-task__title")).to_have_text(
            ["逾期但已完成", "已逾期任務", "今天到期任務", "明天到期任務", "沒有截止日"])
        page.select_option("#task-sort", "priority")
        expect(page.locator(".tp-task__title").first).to_have_text("逾期但已完成")
        page.fill("#task-search", "到期")
        expect(page.locator(".tp-task")).to_have_count(2)
        page.fill("#task-search", "找不到")
        expect(page.get_by_text("沒有符合關鍵字的任務")).to_be_visible()

    def test_ai_plan_fallback_edit_and_save(self):
        page = self.page
        self.ai.queue = [BUSY] * len(MODELS)
        self.open("new-goal.html")
        page.fill("#goal-title", "準備多益考試")
        page.fill("#goal-date", d(30))
        page.get_by_role("button", name="AI 幫我拆解").click()
        expect(page.locator("#app-toast")).to_contain_text("稍後再試")  # 所有模型都失敗
        self.ai.queue = [BUSY]  # 第一個模型忙碌，自動改用第二個
        page.get_by_role("button", name="AI 幫我拆解").click()
        # 串流：拆出來的任務先一個一個顯示在畫面上，完成後才進入預覽頁。
        expect(page.locator("#ai-live-list li")).to_have_count(4)
        expect(page.locator("#ai-live-status")).to_contain_text("完成！共 4 個任務")
        page.wait_for_url("**/ai-preview.html")
        expect(page.locator("#draft-model")).to_have_text("由 Gemini 3.7 Flash 產生")
        rows = page.locator(".app-draft-row")
        expect(rows).to_have_count(4)
        expect(rows.nth(0).locator('[data-field="link"]')).to_have_value(re.compile(r"^https://www\.google\.com/search"))
        rows.nth(0).locator('[data-field="title"]').fill("改過的第一項")
        rows.nth(3).get_by_role("button", name="刪除").click()
        rows.nth(2).get_by_role("button", name="上移").click()
        page.get_by_role("button", name="＋ 加一個任務").click()
        page.reload()
        expect(rows).to_have_count(4)  # 重新整理後草稿仍在
        page.get_by_role("button", name="確認並儲存 4 個任務").click()
        expect(rows.nth(3).locator('[data-field="title"]')).to_have_class(re.compile("tp-input--error"))
        rows.nth(3).locator('[data-field="title"]').fill("報名考試")
        rows.nth(3).locator('[data-field="link"]').fill("abc")
        page.get_by_role("button", name="確認並儲存 4 個任務").click()
        expect(rows.nth(3).locator('[data-field="link"]')).to_have_class(re.compile("tp-input--error"))
        rows.nth(3).locator('[data-field="link"]').fill("https://www.toeic.com.tw/")
        page.get_by_role("button", name="確認並儲存 4 個任務").click()
        page.wait_for_url("**/goal-detail.html?id=*")
        expect(page.locator(".tp-task__title")).to_have_text(["改過的第一項", "第一版任務3", "第一版任務2", "報名考試"])
        expect(page.locator("#goal-ai-summary")).to_contain_text("先打基礎再衝刺")
        expect(page.get_by_role("link", name="▶ 開始任務")).to_have_count(2)
        self.open("ai-preview.html")
        expect(page.get_by_text("目前沒有 AI 任務草稿")).to_be_visible()  # 儲存後草稿清除

    def test_dashboard_and_progress(self):
        page = self.page
        study, gym = self.api("post", "/goals", {"title": "期末專題"}), self.api("post", "/goals", {"title": "健身"})
        self.add_task(study, "整理需求", d(-2), priority="high")
        self.add_task(study, "資料清理", d(0), "in_progress", link="https://pandas.pydata.org/")
        self.add_task(study, "讀第六章", d(0))
        self.add_task(study, "做圖表", d(5))
        self.add_task(study, "完成一", d(-1), "completed")
        self.add_task(gym, "跑步", None, "completed")
        self.open("dashboard.html")
        expect(page.locator("#stat-cards .tp-stat__num")).to_have_text(["6", "2", "4", "1"])
        expect(page.locator("#summary")).to_have_text("今天有 2 件任務到期，1 件已經逾期。")
        expect(page.locator("#upcoming .tp-task")).to_have_count(3)
        expect(page.locator("#ring")).to_contain_text("33%")
        page.locator('[data-filter="week"]').click()
        expect(page.locator("#upcoming .tp-task")).to_have_count(4)
        page.locator(".app-stat-button").click()
        expect(page.locator("#upcoming .tp-task")).to_have_count(1)
        page.get_by_role("button", name="標記完成：整理需求").click()
        expect(page.locator("#stat-cards .tp-stat__num").nth(3)).to_have_text("0")

        self.open("progress.html")
        expect(page.locator("#stat-cards .tp-stat__num").first).to_have_text("50%")
        expect(page.locator(".app-status-row")).to_have_count(3)
        expect(page.locator("#weekly-chart .app-bar")).to_have_count(6)
        expect(page.locator("#weekly-chart .app-bar title").last).to_have_text(re.compile("完成 3 件"))
        page.select_option("#goal-filter", label="健身")
        expect(page.locator("#stat-cards .tp-stat__num").first).to_have_text("100%")
        expect(page.locator("#goals-card")).to_be_hidden()

    def test_calendar_and_task_links(self):
        page = self.page
        goal = self.api("post", "/goals", {"title": "期末專題"})
        self.add_task(goal, "資料清理", d(1), link="https://pandas.pydata.org/")
        self.add_task(goal, "做圖表", d(3))
        self.open(f'goal-detail.html?id={goal["id"]}')
        start = page.locator(".tp-task", has_text="資料清理").get_by_role("link", name="▶ 開始任務")
        expect(start).to_have_attribute("href", "https://pandas.pydata.org/")
        expect(start).to_have_attribute("target", "_blank")
        calendar = page.locator(".tp-task", has_text="做圖表").get_by_role("link", name="＋ 加入 Google 日曆")
        query = parse_qs(urlparse(calendar.get_attribute("href")).query)
        self.assertEqual((query["action"], query["text"]), (["TEMPLATE"], ["做圖表"]))
        self.assertTrue(query["dates"][0].startswith(d(3).replace("-", "")))
        with page.expect_download() as download:
            page.get_by_role("link", name="匯出到日曆").click()
        ics = Path(download.value.path()).read_text(encoding="utf-8")
        self.assertEqual(ics.count("BEGIN:VEVENT"), 2)
        page.locator(".tp-task", has_text="做圖表").get_by_role("button", name="編輯").click()
        page.fill("#task-link", "javascript:alert(1)")
        page.locator("#task-dialog").get_by_role("button", name="儲存").click()
        expect(page.locator("#app-toast")).to_contain_text("格式不正確")  # 危險連結被擋下
        page.fill("#task-link", "https://matplotlib.org/")
        page.locator("#task-dialog").get_by_role("button", name="儲存").click()
        expect(page.locator(".tp-task", has_text="做圖表").get_by_role("link", name="▶ 開始任務")).to_be_visible()

    def test_search_and_goal_status_filter(self):
        page = self.page
        python = self.api("post", "/goals", {"title": "學會 Python"})
        english = self.api("post", "/goals", {"title": "準備多益"})
        self.api("post", "/goals", {"title": "舊計畫"})
        self.add_task(python, "安裝 Python")
        self.add_task(english, "背單字")
        self.open("goals.html")
        expect(page.locator(".app-goal-card")).to_have_count(3)
        # 在目標詳情把「舊計畫」設為已封存
        page.locator(".app-goal-card", has_text="舊計畫").click()
        page.get_by_role("button", name="編輯目標").click()
        page.select_option("#edit-goal-status", "archived")
        page.locator("#goal-dialog").get_by_role("button", name="儲存").click()
        expect(page.locator("#app-toast")).to_contain_text("已更新目標")
        self.open("goals.html")
        page.locator('[data-filter="archived"]').click()
        expect(page.locator(".app-goal-card")).to_have_text([re.compile("舊計畫")])
        page.locator('[data-filter="active"]').click()
        expect(page.locator(".app-goal-card")).to_have_count(2)
        page.locator('[data-filter="all"]').click()
        page.fill("#goal-search", "python")
        expect(page.locator(".app-goal-card")).to_have_count(1)
        expect(page.locator("#task-results .tp-task")).to_have_text([re.compile("安裝 Python")])
        page.fill("#goal-search", "單字")
        expect(page.locator(".app-goal-card")).to_have_count(0)
        expect(page.locator("#task-results .tp-task")).to_have_count(1)
        page.fill("#goal-search", "")
        expect(page.locator("#task-results")).to_be_hidden()
        expect(page.locator(".app-goal-card")).to_have_count(3)

    def test_pages_fit_phone_width(self):
        goal = self.api("post", "/goals", {"title": "很長的目標名稱" * 5})
        self.add_task(goal, "很長的任務名稱" * 8, d(-1), link="https://example.com/" + "a" * 80)
        self.page.set_viewport_size({"width": 375, "height": 800})
        for name in ("dashboard.html", "goals.html", "new-goal.html", "progress.html", f'goal-detail.html?id={goal["id"]}'):
            with self.subTest(page=name):
                self.open(name)
                self.page.wait_for_load_state("networkidle")
                overflow = self.page.evaluate("document.documentElement.scrollWidth - innerWidth")
                self.assertLessEqual(overflow, 0, f"{name} 在手機寬度出現橫向捲動")


if __name__ == "__main__":
    unittest.main()
