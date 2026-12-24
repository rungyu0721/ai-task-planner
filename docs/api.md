# API 說明

所有 API 都以 `/api` 開頭，傳送與回傳 JSON（行事曆檔除外）。啟動伺服器後，可在 http://127.0.0.1:8000/docs 直接測試每一個 API。

## 總覽

| 方法 | 路徑 | 功能 |
|---|---|---|
| POST | `/api/goals` | 新增目標 |
| GET | `/api/goals` | 目標列表 |
| GET | `/api/goals/{goal_id}` | 查詢單一目標 |
| PATCH | `/api/goals/{goal_id}` | 修改目標 |
| DELETE | `/api/goals/{goal_id}` | 刪除目標（連同其任務） |
| POST | `/api/goals/{goal_id}/tasks` | 在目標下新增任務 |
| GET | `/api/goals/{goal_id}/tasks` | 查詢目標的任務 |
| GET | `/api/tasks/{task_id}` | 查詢單一任務 |
| PATCH | `/api/tasks/{task_id}` | 修改任務、標記完成 |
| DELETE | `/api/tasks/{task_id}` | 刪除任務 |
| POST | `/api/ai/plan` | AI 拆解目標，回傳任務草稿（不儲存） |
| POST | `/api/ai/plan/stream` | 同上，但一邊產生一邊回傳任務（網頁使用這個） |
| POST | `/api/ai/save` | 一次儲存目標與確認後的任務 |
| GET | `/api/stats` | 首頁與進度分析的統計資料 |
| GET | `/api/goals/{goal_id}/calendar.ics` | 匯出目標的行事曆檔 |
| GET | `/api/search` | 以關鍵字搜尋目標與任務 |

## 共同規則

- **驗證失敗回傳 422**：必填欄位空白、日期格式錯誤（須為 `YYYY-MM-DD`）、數值超出範圍、傳入不認識的欄位，都會被拒絕。
- **找不到資料回傳 404**，`detail` 為中文說明，例如「找不到此目標」。
- **修改（PATCH）只更新有傳入的欄位**。可以為空的欄位（如 `due_date`、`link`）傳 `null` 表示清除；必填欄位不能傳 `null`。
- **列表**支援 `limit`（1～100，預設 100）與 `offset`（預設 0）。目標依建立時間由新到舊；任務依 `sort_order`、ID 排序。
- **時間**以 UTC 的 ISO 8601 格式回傳（例如 `2026-12-22T08:00:00Z`）。

## 目標

| 欄位 | 型別 | 說明 |
|---|---|---|
| `title` | 文字，必填 | 1～200 字，前後空白會去除 |
| `description` | 文字 | 最多 10000 字 |
| `target_date` | 日期，可空 | 希望完成日期 |
| `weekly_hours` | 整數，可空 | 每週可用時數，1～168 |
| `status` | 只能修改時傳 | `active`（進行中）、`completed`（已完成）、`archived`（已封存，不列入統計） |
| `ai_summary` | 唯讀 | AI 對目標的理解，由 `/api/ai/save` 寫入 |

```http
POST /api/goals
{"title": "準備多益考試", "target_date": "2027-01-15", "weekly_hours": 6}
```

## 任務

| 欄位 | 型別 | 說明 |
|---|---|---|
| `title` | 文字，必填 | 1～200 字 |
| `description` | 文字 | 最多 10000 字 |
| `priority` | 文字 | `high`、`medium`（預設）、`low` |
| `due_date` | 日期，可空 | 截止日期 |
| `estimated_minutes` | 整數，可空 | 預估分鐘數，至少 1 |
| `sort_order` | 整數 | 顯示順序，0 以上 |
| `link` | 網址，可空 | 只接受 `http://` 或 `https://` 開頭 |
| `status` | 只能修改時傳 | `todo`（新增時固定）、`in_progress`、`completed` |
| `source` | 唯讀 | `manual`（手動新增）或 `ai`（AI 產生） |
| `completed_at` | 唯讀 | 改為 `completed` 時記錄；再改回其他狀態時清除 |

```http
PATCH /api/tasks/12
{"status": "completed"}
```

## AI 拆解

### `POST /api/ai/plan`

傳入與新增目標相同的欄位，回傳 AI 草稿，**不會寫入資料庫**。

依序嘗試 Gemini 3.8 Flash → 3.7 Flash → 3.5 Flash → 2.5 Flash → 3.1 Flash Lite：遇到忙碌（503）、額度用完（429）、逾時或回傳格式不正確時改用下一個。全部失敗，或尚未設定金鑰時，回傳 **503**，`detail` 為給使用者看的中文提示。

```json
{
  "summary": "先用模擬測驗找出弱點，再分別加強聽力與閱讀。",
  "assumptions": ["目前約 650 分"],
  "tasks": [
    {"title": "完成一回完整模擬測驗", "description": "", "priority": "high", "due_date": "2026-12-25",
     "estimated_minutes": 120, "sort_order": 0, "link": "https://www.google.com/search?q=..."}
  ],
  "model": "models/gemini-3.8-flash",
  "model_name": "Gemini 3.8 Flash"
}
```

`link` 由 AI 提供的搜尋關鍵字轉成 Google 搜尋連結；不需要上網的任務為 `null`。

### `POST /api/ai/plan/stream`

傳入的欄位與 `/api/ai/plan` 相同，但 AI 每寫完一個任務就先回傳，畫面可以一個一個顯示。回應格式為 `application/x-ndjson`，**每行一個 JSON**：

```json
{"type": "model", "model": "models/gemini-3.8-flash", "model_name": "Gemini 3.8 Flash"}
{"type": "model", "model": "models/gemini-3.5-flash", "model_name": "Gemini 3.5 Flash"}
{"type": "task", "task": {"title": "完成一回完整模擬測驗", "priority": "high", "sort_order": 0, "...": "..."}}
{"type": "done", "plan": {"summary": "...", "tasks": ["..."], "model": "models/gemini-3.5-flash"}}
```

- `model`：開始使用某個模型；出現第二次表示前一個模型忙碌，已顯示的任務要清掉重來。
- `task`：又完成一個任務，格式與草稿中的任務相同。
- `done`：完整草稿，內容與 `/api/ai/plan` 的回應相同，以這份為準。
- `error`：所有模型都無法使用，`detail` 為給使用者看的提示（HTTP 狀態仍是 200，因為回應已經開始傳送）。

**加速設定**：3.x 模型思考等級設為 LOW、2.5 關閉思考；最後一個以外的模型 15 秒沒有回傳文字就換下一個（最後一個等 60 秒）；失敗過的模型 5 分鐘內排到最後。

### `POST /api/ai/save`

```json
{"goal": {"title": "準備多益考試", "target_date": "2027-01-15"},
 "summary": "AI 對目標的理解",
 "tasks": [{"title": "完成一回完整模擬測驗", "priority": "high", "due_date": "2026-12-25"}]}
```

在同一個交易中建立目標與 1～50 個任務，任務順序依陣列先後，來源標記為 `ai`；任何一筆不正確就全部不儲存。成功回傳 201 與新目標。

## 統計 `GET /api/stats`

| 參數 | 說明 |
|---|---|
| `today` | 使用者當地的今天（`YYYY-MM-DD`）；未提供時用伺服器日期。用來判斷逾期 |
| `goal_id` | 只統計某個目標；未提供時統計所有未封存的目標 |

回傳：`total`、`completed`、`in_progress`、`todo`、`overdue`、`due_today`、`completion_rate`（%）、`goal_count`、`completed_this_week`、`completed_last_week`，以及：

- `weekly`：最近 6 週（星期一起算）每週完成數
- `goals`：各目標的任務數、完成數、逾期數與百分比
- `upcoming`：未完成且 7 天內到期（含已逾期）的任務，依日期、優先級排序，附 `goal_title`
- `attention`：需要注意的任務，`reason` 為 `overdue`（逾期）或 `stale`（進行中超過 7 天沒更新）

## 行事曆 `GET /api/goals/{goal_id}/calendar.ics`

下載 iCalendar 檔（`text/calendar`），每個有截止日期、未完成的任務為截止當天的全天活動，說明內含目標名稱、任務說明、預估時間與任務連結。可匯入 Google 日曆：設定 → 匯入與匯出。

## 搜尋 `GET /api/search?q=關鍵字`

搜尋名稱或說明包含關鍵字的目標與任務（英文不分大小寫，各最多 50 筆）。任務附 `goal_title`，未完成的排在前面。`%`、`_` 照字面搜尋。

```json
{"goals": [{"id": 1, "title": "學會 Python", "...": "..."}],
 "tasks": [{"id": 3, "title": "安裝 Python", "goal_title": "學會 Python", "...": "..."}]}
```
