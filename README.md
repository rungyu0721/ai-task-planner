# AI 智慧任務規劃與管理系統

結合 AI 技術，協助使用者將複雜目標拆解為具體任務，並透過任務管理與進度追蹤提升效率。

## 技術
- 後端：Python FastAPI
- 資料庫：SQLite
- 前端：HTML / CSS / JavaScript、Chart.js

## 執行方式

```powershell
# 第一次：建立虛擬環境並安裝套件
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 啟動伺服器
uvicorn backend.main:app --reload
```

- 網站首頁：http://127.0.0.1:8000
- API 測試頁面：http://127.0.0.1:8000/docs

## 專案結構
```
backend/    後端程式（API、資料庫）
frontend/   前端頁面（HTML、CSS、JS）
```

## 第二週：前端介面雛形

已整合提供的 task-planner-ui 設計，保留原有配色與版面。
沿用上述 FastAPI 啟動方式，不需要另外啟動 Live Server 或安裝前端套件。

- 開啟 http://127.0.0.1:8000，會進入首頁。
- 展示動線：首頁 → 新增目標 → AI 任務草稿 → 確認並儲存 → 目標詳情。
- 側邊選單可切換首頁、目標詳情與進度分析；小螢幕提供上方導覽。
- 手機版設計示意：http://127.0.0.1:8000/static/pages/mobile.html。
- 所有任務、統計與 AI 文字都是固定範例；確認儲存只切換頁面，不會寫入資料。
- 表單目前是視覺稿，尚不能輸入；其餘未實作按鈕會顯示提示。
- 第三週已新增資料庫與目標、任務的新增、查詢、修改、刪除 API；前端串接與 AI 功能依後續週次實作。`/api/hello`、`/docs` 繼續可用。

前端結構：`frontend/pages/` 為六個展示頁面，`frontend/css/` 為樣式，
`frontend/integration.js` 處理後端連線狀態與示意提示。
`frontend/tokens.json`、`frontend/設計規範.md` 與 `frontend/DESIGN-README.md`
保留原始設計參考；原始 README 的 Live Server 操作不適用於整合後的入口。

## 第三週：SQLite 與基礎 API

啟動指令不變，首次啟動會自動建立 `backend/data/task_planner.db`，不需要另裝資料庫套件。
資料檔已由 `.gitignore` 的 `*.db` 排除，不提交 Git。重新啟動不會清空資料，也不會自動塞入範例資料。

| 方法 | 路徑 | 功能 |
|---|---|---|
| POST | `/api/goals` | 新增目標 |
| GET | `/api/goals` | 目標列表 |
| GET | `/api/goals/{goal_id}` | 查詢單一目標 |
| POST | `/api/goals/{goal_id}/tasks` | 在指定目標下新增任務 |
| GET | `/api/goals/{goal_id}/tasks` | 查詢指定目標的任務 |
| GET | `/api/tasks/{task_id}` | 查詢單一任務 |
| PATCH | `/api/goals/{goal_id}` | 修改目標（只更新有傳入的欄位） |
| DELETE | `/api/goals/{goal_id}` | 刪除目標（連同其任務） |
| PATCH | `/api/tasks/{task_id}` | 修改任務；`status` 改為 `completed` 即標記完成 |
| DELETE | `/api/tasks/{task_id}` | 刪除任務 |

列表支援 `limit`（1～100，預設 100）與 `offset`（預設 0）。
目標依 ID 由新到舊；任務依 `sort_order`、ID 由小到大。

操作範例與驗收步驟見 [第三週操作說明](docs/week3-api.md)。
目前網頁仍使用第二週假資料；新增資料請在 `/docs` 查看，第四週再串接網頁。

執行自動測試（使用臨時資料庫，不更動正式資料）：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 第四週：前後端串接

目標與任務管理已改用資料庫的真實資料，從側邊選單的「我的目標」進入。

- **我的目標**（`goals.html`）：列出所有目標與完成進度。
- **新增目標**：填寫表單後按「不用 AI，手動建立」即寫入資料庫；「AI 幫我拆解」於第 6～8 週串接。
- **目標詳情**（`goal-detail.html?id=目標ID`）：新增、編輯、刪除任務，勾選完成／取消完成，依狀態篩選；可編輯或刪除目標（刪除前會確認）。
- 首頁、進度分析與 AI 預覽頁仍為範例資料，依後續週次串接。

前端程式位於 `frontend/js/`：`api.js` 為共用工具（呼叫 API、提示訊息、表單讀寫），其餘檔案各對應一個頁面。

## 第五週：日期、優先級與逾期判斷

- **逾期判斷**：任務有截止日期、尚未完成，且截止日早於今天（以使用者電腦的日期為準），即視為逾期。已完成的任務不算逾期。
- **目標詳情**：逾期任務的截止日期顯示為紅色，並加上「逾期」標籤與「逾期 N 天」；今天或明天到期的任務也會提示。新增「逾期」分頁可只看逾期任務。
- **排序**：可切換「預設順序」、「截止日期」（未設定日期的排最後）、「優先級」（高→中→低，同級再依截止日期）。
- **我的目標**：目標卡片會顯示有幾個任務逾期。

判斷與排序邏輯位於 `frontend/js/api.js` 的 `isOverdue`、`dueHint`、`sortTasks`。

## 第六週：AI 提示詞與 JSON 輸出格式

`backend/ai_planner.py` 負責 AI 任務拆解的「問法」與「回傳格式」：

- **提示詞**（`build_prompt`）：帶入目標名稱、說明、今天日期、希望完成日期與每週可用時間，並規定拆解規則：3～12 個任務、以動詞開頭、每個 5～600 分鐘、截止日期介於今天與完成日期之間且平均分配、總時間不超過可用時間。
- **輸出格式**（`AiPlan`）：`summary`（整體規劃說明）與 `tasks`（每個任務含 `title`、`description`、`priority`、`due_date`、`estimated_minutes`），欄位與資料庫的任務對應。呼叫 Gemini 時設定只回傳符合此結構的 JSON。
- **檢查**（`parse_plan`）：去除 ```json 標記、驗證欄位與數值；截止日期超出範圍時自動調整到今天或完成日期；其他錯誤（不是 JSON、缺欄位、優先級錯誤等）回傳清楚的錯誤訊息。

實際測試 AI 拆解（需要 `.env` 的金鑰）：

```powershell
.\.venv\Scripts\python.exe scripts\try_ai_plan.py
.\.venv\Scripts\python.exe scripts\try_ai_plan.py "準備多益考試" --description "目標 800 分" --days 30 --hours 6 --show-prompt
```

`tests/test_ai_planner.py` 以假的 AI 回應測試提示詞與檢查邏輯，不會呼叫 Gemini、不消耗額度。網頁串接與失敗時改用其他模型於第七週完成。

## 第七週：AI 串接與錯誤處理

- **API**：`POST /api/ai/plan` 傳入目標（與新增目標相同的欄位），回傳 AI 任務草稿（`summary`、`assumptions`、`tasks`、實際使用的模型）。草稿不會寫入資料庫。
- **自動切換模型**：依序嘗試 Gemini 3.8 Flash → 3.5 Flash → 2.5 Flash。遇到忙碌（503）、額度用完（429）、逾時或回傳格式錯誤時，自動改用下一個；三個都失敗才回傳 503 與中文提示。未設定或金鑰錯誤時直接提示，不再嘗試其他模型。
- **網頁**：「新增目標」頁的「AI 幫我拆解」已可使用，拆解完成後進入預覽頁；失敗時顯示提示，仍可改用手動建立。
- 程式位於 `backend/ai_planner.py`（`generate_plan`、`gemini_generator`）與 `backend/ai_routes.py`。

## 第八週：AI 預覽、修改與儲存

- **AI 任務預覽頁**（`ai-preview.html`）：顯示 AI 對目標的理解、AI 的假設與任務草稿。每個任務可直接修改名稱、說明、優先級、日期與預估時間，也可以上移、下移、刪除、新增，或整份重新產生。草稿暫存在瀏覽器分頁中，重新整理不會消失。
- **儲存**：按「確認並儲存」時呼叫 `POST /api/ai/save`，在同一個交易中建立目標與所有任務（任務來源標記為 `ai`，順序依畫面排列）；任何一筆資料不正確就全部不儲存。儲存後自動進入目標詳情頁，並顯示 AI 的規劃說明。

自動測試 `tests/test_ai_api.py` 使用假的 AI 模擬「3.8 忙碌、3.5 格式錯誤、2.5 成功」等情況，不會呼叫 Gemini。

## 第九週：首頁統計卡片

首頁（`dashboard.html`）改用真實資料：

- **統計卡片**：總任務數（含進行中的目標數）、已完成（本週完成幾件）、未完成（含進行中幾件）、逾期（點擊可直接查看逾期任務）。
- **近期任務**：分「今天」（今天到期與已逾期）、「本週」（7 天內到期）、「逾期」三個分頁，可直接勾選完成，並顯示所屬目標。
- **整體完成率**圓環與各狀態數量，以及**各目標進度**。
- 統計資料由 `GET /api/stats` 提供（`backend/stats_routes.py`）。前端會傳入使用者當地的今天日期，逾期判斷與畫面一致；封存的目標不列入統計。

## 第十週：進度分析圖表

進度分析頁（`progress.html`）改用真實資料，可選擇「全部目標」或單一目標：

- **統計卡片**：完成率、已完成（本週與上週）、未完成、逾期。
- **任務狀態分布**：已完成、進行中、待辦各一列橫條，直接標示數量與比例。
- **每週完成數**：最近 6 週（每週從星期一開始）的長條圖，滑鼠移到長條上可看日期範圍與數量。
- **各目標進度**與**需要注意的任務**（逾期，或進行中超過 7 天沒更新）。
- 圖表以 SVG 繪製（`frontend/js/charts.js`），不需額外套件；顏色沿用設計稿的狀態色，並以文字標示數量，不只靠顏色辨識。

## 老師建議：Google 日曆與任務連結

- **加入 Google 日曆**：有截止日期、未完成的任務下方有「＋ 加入 Google 日曆」，點擊後開啟 Google 日曆並自動帶入任務名稱、說明與日期（全天活動），按儲存即可。不需要登入設定或額外金鑰。
- **整個目標匯出到日曆**：目標詳情頁的「匯出到日曆」會下載 `.ics` 檔（`GET /api/goals/{id}/calendar.ics`），在 Google 日曆「設定 → 匯入與匯出」匯入即可一次加入所有任務。
- **任務連結**：任務新增 `link` 欄位，有連結的任務會顯示「▶ 開始任務」，點擊直接開啟。AI 拆解時會為需要查資料或練習的任務提供搜尋關鍵字，系統轉成 Google 搜尋連結（AI 自己寫的網址常常不存在，搜尋連結一定打得開）；使用者可在預覽頁或編輯任務時換成任何網址。只接受 `http://` 或 `https://` 開頭的網址，避免危險連結。
- 舊的資料庫啟動時會自動加上 `link` 欄位，原有資料不受影響。

自動測試 `tests/test_stats_calendar.py` 涵蓋任務連結、統計數字、需要注意的任務、行事曆檔格式與舊資料庫升級。
