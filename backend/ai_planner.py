"""AI 任務拆解：產生提示詞、規定 JSON 輸出格式、檢查 AI 回傳的內容（第六週），
以及呼叫 Gemini、失敗時自動改用備用模型（第七週）。
加速：減少模型「思考」、前面的模型等太久就換下一個、最近忙碌的模型先跳過。
"""
from collections.abc import Callable
from datetime import date
import json
import logging
import math
import os
import re
import threading
import time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

MIN_TASKS = 3
MAX_TASKS = 12

# 依序嘗試的模型：前一個忙碌、額度用完或回傳格式錯誤時，改用下一個。
MODELS = ("models/gemini-3.8-flash", "models/gemini-3.5-flash", "models/gemini-2.5-flash")
MODEL_NAMES = {model: model.removeprefix("models/").replace("gemini-", "Gemini ").replace("-flash", " Flash")
               for model in MODELS}
# 這些錯誤換一個模型可能就會成功：429 額度用完、500/503/504 伺服器忙碌或逾時。
RETRYABLE_CODES = {429, 500, 503, 504}
# 前面的模型最多等多久就換下一個（秒）；最後一個模型沒有退路，等久一點。
FALLBACK_TIMEOUT = 30
LAST_TIMEOUT = 60
# 模型失敗後，多久之內先跳過它（秒）。
COOLDOWN_SECONDS = 300

logger = logging.getLogger(__name__)

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class AiTask(BaseModel):
    """AI 產生的單一任務；欄位與 TaskCreate 對應，之後可直接存入資料庫。"""
    model_config = ConfigDict(extra="ignore")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Text = ""
    priority: Literal["high", "medium", "low"]
    due_date: date | None = None
    estimated_minutes: int = Field(ge=5, le=600)
    # 第十週：點擊任務即可開始的搜尋關鍵字，系統會轉成搜尋連結；不需要時留空。
    search_query: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""


class AiPlan(BaseModel):
    model_config = ConfigDict(extra="ignore")

    summary: Text
    assumptions: list[Text] = Field(default_factory=list, max_length=5)
    tasks: list[AiTask] = Field(min_length=MIN_TASKS, max_length=MAX_TASKS)


class PlanError(ValueError):
    """AI 回傳的內容無法使用（不是 JSON、缺欄位或格式錯誤）。"""


class AiUnavailable(RuntimeError):
    """所有模型都無法使用，或尚未設定金鑰；訊息會直接顯示給使用者。"""


class ModelError(RuntimeError):
    """單一模型呼叫失敗；retryable 表示可以改用下一個模型。"""

    def __init__(self, message: str, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


# 呼叫 AI 的函式：傳入模型名稱與提示詞，回傳 AI 的文字。測試時可換成假的函式。
Generate = Callable[[str, str], str]


def build_prompt(title: str, description: str = "", target_date: date | None = None,
                 weekly_hours: int | None = None, today: date | None = None) -> str:
    today = today or date.today()
    lines = [
        "你是一位擅長時間管理的學習與專案規劃助理。",
        "請把使用者的目標拆解成具體、可執行的任務，並依照建議的執行順序排列。",
        "",
        "【使用者的目標】",
        f"目標名稱：{title}",
        f"目標說明：{description or '（未提供）'}",
        f"今天日期：{today.isoformat()}",
    ]
    if target_date:
        lines.append(f"希望完成日期：{target_date.isoformat()}（還有 {(target_date - today).days} 天）")
    else:
        lines.append("希望完成日期：未設定（請自行安排合理的進度，約 4 週內完成）")
    budget = available_minutes(target_date, weekly_hours, today)
    if budget:
        lines.append(f"每週可用時間：{weekly_hours} 小時（到期前總共約 {budget} 分鐘）")
    else:
        lines.append("每週可用時間：未設定")
    lines += [
        "",
        "【拆解規則】",
        f"1. 拆成 {MIN_TASKS} 到 {MAX_TASKS} 個任務，每個任務要具體到看了就知道要做什麼，以動詞開頭。",
        "2. 每個任務的預估時間在 5 到 600 分鐘之間；太大的任務請再拆小。",
        "3. 截止日期使用 YYYY-MM-DD 格式，不可早於今天" + ("，也不可晚於希望完成日期。" if target_date else "。"),
        "4. 截止日期要依執行順序由早到晚，並平均分配，不要全部擠在最後幾天。",
        "5. 優先級只能是 high、medium、low：關鍵或有先後依賴的任務設為 high。",
        "6. 目標說明不清楚的地方，請自行做合理假設，並列在 assumptions（1～3 點），讓使用者確認。",
        "7. 需要查資料、練習或看教學的任務，在 search_query 提供搜尋關鍵字（例如「多益 Part 2 聽力練習題」），"
        "讓使用者點一下就能開始；不要提供網址。不需要上網的任務（例如和組員開會）留空字串。",
    ]
    if budget:
        lines.append(f"8. 所有任務的預估時間加總，盡量不要超過 {budget} 分鐘。")
    lines += [
        "",
        "【輸出格式】",
        "只輸出一個 JSON 物件，不要加任何其他文字，欄位如下：",
        '{"summary": "一兩句話說明你對目標的理解與整體規劃", "assumptions": ["你做的假設"],'
        ' "tasks": [{"title": "任務名稱", "description": "簡短說明",'
        ' "priority": "high", "due_date": "YYYY-MM-DD", "estimated_minutes": 60, "search_query": "搜尋關鍵字"}]}',
        "所有文字使用繁體中文。",
    ]
    return "\n".join(lines)


def available_minutes(target_date: date | None, weekly_hours: int | None, today: date) -> int | None:
    """到期前大約可用的總分鐘數；資料不足時回傳 None。"""
    if not target_date or not weekly_hours:
        return None
    weeks = max((target_date - today).days, 1) / 7
    return math.ceil(weeks * weekly_hours * 60)


def parse_plan(text: str, today: date | None = None, target_date: date | None = None) -> AiPlan:
    """把 AI 回傳的文字轉成 AiPlan；日期超出範圍時調整到範圍內，其他錯誤丟出 PlanError。"""
    today = today or date.today()
    # 有些模型會把 JSON 包在 ```json ... ``` 裡，先拿掉。
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    raw = match.group(1) if match else text.strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise PlanError(f"AI 回傳的不是正確的 JSON：{error.msg}") from error
    try:
        plan = AiPlan.model_validate(data)
    except ValidationError as error:
        first = error.errors()[0]
        place = ".".join(str(part) for part in first["loc"]) or "整體"
        raise PlanError(f"AI 回傳的格式不正確（{place}：{first['msg']}）") from error

    latest = target_date if target_date and target_date >= today else None
    for task in plan.tasks:
        if task.due_date and task.due_date < today:
            task.due_date = today
        if task.due_date and latest and task.due_date > latest:
            task.due_date = latest
    return plan


class ModelCooldown:
    """記住最近失敗的模型：冷卻時間內先跳過它，直接用下一個，不用每次都重新等它失敗。"""

    def __init__(self, seconds: float = COOLDOWN_SECONDS, clock: Callable[[], float] = time.monotonic):
        self.seconds = seconds
        self.clock = clock
        self._until: dict[str, float] = {}
        self._lock = threading.Lock()

    def failed(self, model: str) -> None:
        with self._lock:
            self._until[model] = self.clock() + self.seconds

    def succeeded(self, model: str) -> None:
        with self._lock:
            self._until.pop(model, None)

    def order(self, models: tuple[str, ...]) -> list[str]:
        """可用的模型照原順序排前面；冷卻中的排到最後，全部都在冷卻時仍然會試。"""
        now = self.clock()
        with self._lock:
            cooling = {model for model, until in self._until.items() if until > now}
        return [m for m in models if m not in cooling] + [m for m in models if m in cooling]


def generate_plan(generate: Generate, title: str, description: str = "", target_date: date | None = None,
                  weekly_hours: int | None = None, today: date | None = None,
                  cooldown: ModelCooldown | None = None) -> tuple[AiPlan, str]:
    """依序嘗試 MODELS，回傳第一個成功且格式正確的規劃，以及實際使用的模型。"""
    today = today or date.today()
    prompt = build_prompt(title, description, target_date, weekly_hours, today)
    for model in cooldown.order(MODELS) if cooldown else MODELS:
        try:
            plan = parse_plan(generate(model, prompt), today, target_date)
        except ModelError as error:
            if not error.retryable:
                raise AiUnavailable(str(error)) from error
            logger.warning("%s 無法使用，改用下一個模型：%s", model, error)
        except PlanError as error:
            logger.warning("%s 回傳格式錯誤，改用下一個模型：%s", model, error)
        else:
            if cooldown:
                cooldown.succeeded(model)
            return plan, model
        if cooldown:
            cooldown.failed(model)
    raise AiUnavailable("AI 目前忙碌中，三個模型都暫時無法使用。請稍後再試，或先手動建立任務。")


def thinking_config(model: str):
    """拆解任務不需要深度推理：2.5 關閉思考，3.x 用最低可用的 LOW（3.8 不支援 MINIMAL）。
    實測 2.5 Flash 從約 6 秒降到約 3 秒。"""
    from google.genai import types
    if "gemini-2.5" in model:
        return types.ThinkingConfig(thinking_budget=0)
    return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)


def gemini_generator() -> Generate:
    """建立呼叫 Gemini 的函式；第一次使用時才讀取金鑰並建立連線。"""
    client = None

    def generate(model: str, prompt: str) -> str:
        nonlocal client
        from google import genai
        from google.genai import errors, types

        if client is None:
            from dotenv import load_dotenv
            load_dotenv()
            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                raise ModelError("尚未設定 AI 金鑰（.env 的 GEMINI_API_KEY），目前無法使用 AI 拆解。", retryable=False)
            # 不使用套件內建的重試：忙碌時直接換下一個模型，比在同一個模型上等待更快。
            client = genai.Client(api_key=api_key, http_options=types.HttpOptions(
                timeout=LAST_TIMEOUT * 1000, retry_options=types.HttpRetryOptions(attempts=1)))
        timeout = LAST_TIMEOUT if model == MODELS[-1] else FALLBACK_TIMEOUT
        try:
            response = client.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", response_schema=AiPlan,
                    thinking_config=thinking_config(model),
                    http_options=types.HttpOptions(timeout=timeout * 1000,
                                                   retry_options=types.HttpRetryOptions(attempts=1))),
            )
        except errors.APIError as error:
            if error.code in RETRYABLE_CODES:
                raise ModelError(f"{error.code} {error.status}", retryable=True) from error
            if error.code in (400, 401, 403) and "API key" in (error.message or ""):
                raise ModelError("AI 金鑰無效，請確認 .env 的 GEMINI_API_KEY。", retryable=False) from error
            raise ModelError(f"{error.code} {error.message}", retryable=True) from error
        except Exception as error:  # 網路中斷、逾時等
            raise ModelError(f"連線失敗：{error}", retryable=True) from error
        return response.text or ""

    return generate
