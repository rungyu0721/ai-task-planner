# AI 智慧任務規劃與管理系統

輸入一個目標（例如「一個月內準備好多益 800 分」），AI 會依照完成期限與每週可用時間，把它拆成具體、有日期與優先級的任務；使用者確認或修改後儲存，再透過首頁統計、逾期提醒與進度圖表追蹤完成情況。

資訊科技專題｜郭容妤（B11256060）

## 主要功能

| 功能 | 說明 |
|---|---|
| AI 任務拆解 | 依目標、期限與每週時間產生 3～12 個任務，附建議日期、優先級、預估時間與「AI 的假設」 |
| 自動切換模型 | Gemini 3.8 Flash 忙碌或額度用完時，依序改用 3.7、3.5、2.5 Flash 與 3.1 Flash Lite |
| 預覽與修改 | AI 草稿可修改、刪除、調整順序、新增或重新產生，確認後才一次儲存 |
| 任務管理 | 新增、編輯、刪除、標記完成；依狀態篩選、依日期或優先級排序、關鍵字篩選 |
| 逾期提醒 | 自動判斷逾期任務並標紅，顯示逾期天數與「今天／明天到期」 |
| 首頁統計 | 總任務、已完成、未完成、逾期卡片；今天、本週、逾期的任務清單；整體完成率 |
| 進度分析 | 任務狀態分布、最近 6 週每週完成數、各目標進度、需要注意的任務 |
| 搜尋 | 以關鍵字搜尋目標與任務，目標可依狀態（進行中、已完成、已封存）篩選 |
| Google 日曆 | 任務一鍵加入 Google 日曆，或將整個目標匯出成 `.ics` 檔匯入 |
| 任務連結 | AI 為需要查資料或練習的任務提供搜尋連結，點「▶ 開始任務」即可開始 |

## 使用技術

| 部分 | 技術 |
|---|---|
| 後端 | Python 3、FastAPI、Pydantic |
| 資料庫 | SQLite（Python 內建，不需另外安裝） |
| AI | Google Gemini API（`google-genai`） |
| 前端 | HTML、CSS、JavaScript（ES 模組），圖表以 SVG 繪製，不使用前端框架 |
| 測試 | unittest（後端 API）、Playwright（瀏覽器端對端，選用） |

## 安裝與執行

需要 Python 3.10 以上。

```powershell
# 第一次：建立虛擬環境並安裝套件
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 設定 Gemini 金鑰：還沒有 .env 時複製 .env.example，再填入 GEMINI_API_KEY（.env 不會提交到 Git）
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

# 啟動伺服器
uvicorn backend.main:app --reload
```

- 網站：http://127.0.0.1:8000
- API 文件（可直接測試）：http://127.0.0.1:8000/docs

首次啟動會自動建立 `backend/data/task_planner.db`。沒有設定金鑰時，AI 拆解會顯示提示，其他功能都能正常使用。

### 展示用資料

```powershell
python scripts/seed_demo.py                              # 建立 backend/data/demo.db
$env:TASK_PLANNER_DB = "backend/data/demo.db"            # 改用展示資料庫
uvicorn backend.main:app --reload
Remove-Item Env:TASK_PLANNER_DB                          # 用完後改回平常的資料
```

展示資料的日期以執行當天為基準，任何一天執行都會有逾期、今天到期與每週完成紀錄。

## 測試

```powershell
# 後端 API 測試（39 項，使用臨時資料庫，不影響平常的資料，也不會呼叫 AI）
python -m unittest discover -s tests -v

# 瀏覽器端對端測試（7 項，需要 Microsoft Edge）
pip install -r requirements-dev.txt
python -m unittest tests.e2e_browser -v
```

測試項目與結果見 [測試報告](docs/test-report.md)。

## 專案結構

```
backend/
  main.py             建立應用程式、掛載前端頁面與各組 API
  database.py         SQLite 連線、建立資料表、舊資料庫自動升級
  schemas.py          輸入驗證與輸出格式（Pydantic）
  routes.py           目標與任務的新增、查詢、修改、刪除
  ai_planner.py       AI 提示詞、JSON 格式檢查、呼叫 Gemini 與自動切換模型
  ai_routes.py        AI 拆解與確認儲存 API
  stats_routes.py     首頁與進度分析的統計
  calendar_routes.py  匯出行事曆檔（.ics）
  search_routes.py    關鍵字搜尋
frontend/
  pages/              各頁面 HTML
  js/                 各頁面程式；api.js 為共用工具，charts.js 為圖表
  css/                設計稿樣式（tokens.css、style.css）與新增元件樣式（app.css）
scripts/
  seed_demo.py        建立展示用資料庫
  try_ai_plan.py      在終端機測試 AI 拆解
tests/                自動測試
docs/                 文件
```

## 文件

| 文件 | 內容 |
|---|---|
| [使用說明](docs/user-guide.md) | 各頁面的操作方式 |
| [API 說明](docs/api.md) | 所有 API 的路徑、參數與回應 |
| [資料庫設計](docs/ERD.md) | 資料表、欄位與設計決策 |
| [測試報告](docs/test-report.md) | 測試項目、結果與修正的問題 |
| [展示流程](docs/demo-script.md) | 期末 Demo 的操作順序與講稿 |
| [期末簡報大綱](docs/final-presentation.md) | 每頁投影片的重點 |
| [開發紀錄](docs/progress-log.md) | 第 2～10 週的開發內容 |

## 安全注意事項

- Gemini 金鑰只放在 `.env`，不要放進 `.env.example`、程式碼或截圖；提交前先用 `git status` 確認 `.env` 沒有出現。
- 使用者輸入的文字一律跳脫後才顯示；任務連結只接受 `http://`、`https://` 開頭的網址。
