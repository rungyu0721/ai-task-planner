"""第七、八週：自動切換備用模型、AI 拆解 API 與儲存 API；用假的 AI，不呼叫 Gemini。"""
from datetime import date, timedelta
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.request import Request, urlopen

from backend.ai_planner import (MODELS, AiUnavailable, ModelCooldown, ModelError, TaskScanner, generate_plan,
                                stream_plan)
from tests import test_api

GOOD_REPLY = json.dumps({
    "summary": "分兩階段準備",
    "assumptions": ["每天晚上讀書"],
    "tasks": [{"title": f"任務{i}", "description": "", "priority": "medium",
               "due_date": (date.today() + timedelta(days=i)).isoformat(), "estimated_minutes": 30,
               "search_query": "多益 聽力練習" if i == 1 else ""}
              for i in range(1, 4)],
}, ensure_ascii=False)


class FakeAi:
    """依序回應每次呼叫：字串表示 AI 的回覆，例外則直接丟出。"""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.models = []

    def __call__(self, model, prompt):
        self.models.append(model)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


BUSY = ModelError("503 UNAVAILABLE", retryable=True)
NO_KEY = ModelError("尚未設定 AI 金鑰", retryable=False)


class FallbackTests(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.WARNING)  # 切換模型的警告訊息不印在測試結果裡
        self.addCleanup(logging.disable, logging.NOTSET)

    def test_first_model_succeeds(self):
        ai = FakeAi(GOOD_REPLY)
        plan, model = generate_plan(ai, "準備期中考")
        self.assertEqual(model, MODELS[0])
        self.assertEqual(len(plan.tasks), 3)
        self.assertEqual(plan.assumptions, ["每天晚上讀書"])
        self.assertEqual(ai.models, [MODELS[0]])

    def test_falls_back_in_order(self):
        # 第一個忙碌、第二個回傳的不是 JSON、第三個成功。
        ai = FakeAi(BUSY, "抱歉，我無法回答", GOOD_REPLY)
        _, model = generate_plan(ai, "準備期中考")
        self.assertEqual(model, MODELS[2])
        self.assertEqual(ai.models, list(MODELS[:3]))

    def test_all_models_fail(self):
        ai = FakeAi(*[BUSY] * len(MODELS))
        with self.assertRaises(AiUnavailable) as context:
            generate_plan(ai, "準備期中考")
        self.assertIn("稍後再試", str(context.exception))
        self.assertEqual(ai.models, list(MODELS))

    def test_missing_key_stops_immediately(self):
        ai = FakeAi(NO_KEY)
        with self.assertRaises(AiUnavailable) as context:
            generate_plan(ai, "準備期中考")
        self.assertIn("金鑰", str(context.exception))
        self.assertEqual(len(ai.models), 1)  # 換模型也沒用，不再嘗試

    def test_busy_models_are_skipped_for_a_while(self):
        now = [0.0]
        cooldown = ModelCooldown(seconds=300, clock=lambda: now[0])
        # 第一次：前兩個忙碌，第三個成功。
        generate_plan(FakeAi(BUSY, BUSY, GOOD_REPLY), "準備期中考", cooldown=cooldown)
        # 5 分鐘內：直接先用第三個，不再等前兩個失敗。
        now[0] = 60
        ai = FakeAi(GOOD_REPLY)
        _, model = generate_plan(ai, "準備期中考", cooldown=cooldown)
        self.assertEqual((model, ai.models), (MODELS[2], [MODELS[2]]))
        # 其他模型也都失敗時，冷卻中的模型仍會被嘗試。
        ai = FakeAi(*[BUSY] * (len(MODELS) - 2), GOOD_REPLY)
        _, model = generate_plan(ai, "準備期中考", cooldown=cooldown)
        self.assertEqual(ai.models, [*MODELS[2:], MODELS[0]])
        # 冷卻時間過後恢復原本順序。
        now[0] = 1000
        ai = FakeAi(GOOD_REPLY)
        generate_plan(ai, "準備期中考", cooldown=cooldown)
        self.assertEqual(ai.models, [MODELS[0]])


def pieces(text, size=7):
    """把 AI 的回覆切成小段，模擬串流一段一段送來。"""
    return (text[i:i + size] for i in range(0, len(text), size))


class StreamTests(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.WARNING)
        self.addCleanup(logging.disable, logging.NOTSET)

    def test_scanner_finds_each_finished_task(self):
        tricky = json.dumps({"summary": "用 {大括號} 和 \"引號\"", "tasks": [
            {"title": "讀 {第一章}", "description": "注意 \"}\" 符號", "priority": "high", "estimated_minutes": 30},
            {"title": "寫筆記", "priority": "low", "estimated_minutes": 20},
        ]}, ensure_ascii=False)
        scanner, titles = TaskScanner(), []
        for index, chunk in enumerate(pieces(tricky, 1)):
            found = scanner.feed(chunk)
            titles += [task.title for task in found]
            if found and found[0].title == "讀 {第一章}":
                self.assertLess(index, len(tricky) - 10)  # 第一個任務寫完就出現，不用等整份回覆
        self.assertEqual(titles, ["讀 {第一章}", "寫筆記"])
        self.assertEqual(scanner.text, tricky)

    def test_stream_reports_progress_and_restarts_on_fallback(self):
        ai = FakeAi(BUSY, pieces(GOOD_REPLY))
        events = list(stream_plan(ai, "準備期中考"))
        self.assertEqual([kind for kind, _ in events], ["model", "model", "task", "task", "task", "plan"])
        self.assertEqual([value for kind, value in events if kind == "model"], list(MODELS[:2]))
        plan, model = events[-1][1]
        self.assertEqual((model, len(plan.tasks)), (MODELS[1], 3))


class AiApiTests(unittest.TestCase):
    request = test_api.ApiTests.request

    def start(self, ai):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        server = test_api.running_app(Path(temp.name) / "test.db", ai)
        self.base = server.__enter__()
        self.addCleanup(server.__exit__, None, None, None)

    def setUp(self):
        logging.disable(logging.WARNING)
        self.addCleanup(logging.disable, logging.NOTSET)

    def test_plan_returns_draft_without_saving(self):
        self.start(FakeAi(BUSY, GOOD_REPLY))
        status, draft = self.request("/api/ai/plan", {"title": "準備期中考", "weekly_hours": 5})
        self.assertEqual(status, 200)
        self.assertEqual(draft["model"], MODELS[1])
        self.assertEqual(draft["model_name"], "Gemini 3.7 Flash")
        self.assertEqual(draft["summary"], "分兩階段準備")
        self.assertEqual([task["sort_order"] for task in draft["tasks"]], [0, 1, 2])
        # 搜尋關鍵字轉成搜尋連結；沒有關鍵字的任務沒有連結。
        self.assertEqual([task["link"] for task in draft["tasks"]],
                         ["https://www.google.com/search?q=%E5%A4%9A%E7%9B%8A+%E8%81%BD%E5%8A%9B%E7%B7%B4%E7%BF%92", None, None])
        self.assertEqual(self.request("/api/goals"), (200, []))  # 草稿不寫入資料庫

    def test_plan_errors(self):
        self.start(FakeAi(*[BUSY] * len(MODELS)))
        self.assertEqual(self.request("/api/ai/plan", {"title": " "})[0], 422)
        status, body = self.request("/api/ai/plan", {"title": "準備期中考"})
        self.assertEqual(status, 503)
        self.assertIn("稍後再試", body["detail"])

    def stream(self, body):
        request = Request(self.base + "/api/ai/plan/stream", json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request) as response:
            self.assertEqual(response.headers["Content-Type"], "application/x-ndjson")
            return [json.loads(line) for line in response.read().decode().splitlines()]

    def test_plan_stream(self):
        self.start(FakeAi(BUSY, pieces(GOOD_REPLY)))
        events = self.stream({"title": "準備期中考"})
        self.assertEqual([event["type"] for event in events], ["model", "model", "task", "task", "task", "done"])
        self.assertEqual(events[1]["model_name"], "Gemini 3.7 Flash")
        self.assertEqual([event["task"]["title"] for event in events[2:5]], ["任務1", "任務2", "任務3"])
        self.assertEqual([event["task"]["sort_order"] for event in events[2:5]], [0, 1, 2])
        self.assertTrue(events[2]["task"]["link"].startswith("https://www.google.com/search?q="))
        self.assertEqual(events[-1]["plan"]["model"], MODELS[1])
        self.assertEqual(len(events[-1]["plan"]["tasks"]), 3)
        self.assertEqual(self.request("/api/goals"), (200, []))  # 草稿不寫入資料庫

    def test_plan_stream_error(self):
        self.start(FakeAi(*[BUSY] * len(MODELS)))
        events = self.stream({"title": "準備期中考"})
        self.assertEqual([event["type"] for event in events], ["model"] * len(MODELS) + ["error"])
        self.assertIn("稍後再試", events[-1]["detail"])

    def test_save_creates_goal_and_tasks(self):
        self.start(FakeAi())
        body = {"goal": {"title": "準備期中考", "target_date": "2026-12-31", "weekly_hours": 5},
                "summary": "分兩階段準備",
                "tasks": [{"title": "後做", "priority": "low", "sort_order": 9},
                          {"title": "先做", "priority": "high", "due_date": "2026-12-10", "estimated_minutes": 45,
                           "link": "https://example.com/start"}]}
        status, goal = self.request("/api/ai/save", body)
        self.assertEqual(status, 201)
        self.assertEqual(goal["ai_summary"], "分兩階段準備")
        tasks = self.request(f'/api/goals/{goal["id"]}/tasks')[1]
        self.assertEqual([task["title"] for task in tasks], ["後做", "先做"])  # 依傳入順序
        self.assertEqual([task["sort_order"] for task in tasks], [0, 1])
        self.assertEqual({task["source"] for task in tasks}, {"ai"})
        self.assertEqual(tasks[1]["estimated_minutes"], 45)
        self.assertEqual(tasks[1]["link"], "https://example.com/start")

    def test_save_is_all_or_nothing(self):
        self.start(FakeAi())
        goal = {"title": "準備期中考"}
        for tasks in ([], [{"title": "好的"}, {"title": "  "}], [{"title": "x", "estimated_minutes": 0}]):
            with self.subTest(tasks=tasks):
                self.assertEqual(self.request("/api/ai/save", {"goal": goal, "tasks": tasks})[0], 422)
        self.assertEqual(self.request("/api/ai/save", {"goal": {"title": ""}, "tasks": [{"title": "x"}]})[0], 422)
        self.assertEqual(self.request("/api/goals"), (200, []))


if __name__ == "__main__":
    unittest.main()
