# 資料庫設計（ERD）

第一版採**單一使用者模式**，暫不建立 `users` 資料表；之後若加入登入功能，再於 `goals` 加上 `user_id`。

已實作 `goals`、`tasks` 與關聯索引；第十週新增 `tasks.link`（舊資料庫啟動時自動補上）。
`ai_generation_logs` 為選用設計，最後沒有建表：AI 切換模型的過程改寫在伺服器記錄（log）中，見設計決策 6。
SQLite 以 TEXT 儲存日期（YYYY-MM-DD）與 UTC 時間（ISO 8601）；API 提供型別驗證。

## 關聯圖

```mermaid
erDiagram
    goals ||--o{ tasks : "包含"
    goals ||--o{ ai_generation_logs : "記錄（選用）"

    goals {
        INTEGER id PK
        VARCHAR title "目標名稱，必填"
        TEXT description "目標說明"
        DATE target_date "希望完成日期，可空"
        INTEGER weekly_hours "每週可用時間（小時），可空"
        TEXT ai_summary "AI 對目標的理解，可空"
        VARCHAR status "active / completed / archived"
        DATETIME created_at
        DATETIME updated_at
    }

    tasks {
        INTEGER id PK
        INTEGER goal_id FK "所屬目標"
        VARCHAR title "任務名稱，必填"
        TEXT description "任務說明"
        VARCHAR status "todo / in_progress / completed"
        VARCHAR priority "high / medium / low"
        DATE due_date "截止日期，可空"
        INTEGER estimated_minutes "預估分鐘數，可空"
        INTEGER sort_order "顯示順序"
        VARCHAR source "ai / manual"
        TEXT link "任務連結（http/https），可空"
        DATETIME completed_at "完成時間，可空"
        DATETIME created_at
        DATETIME updated_at
    }

    ai_generation_logs {
        INTEGER id PK
        INTEGER goal_id FK "相關目標，可空"
        VARCHAR model_name "使用的模型"
        VARCHAR status "success / failed"
        TEXT error_message "錯誤訊息，可空"
        DATETIME created_at
    }
```

## 關係說明

| 關係 | 說明 |
|---|---|
| goals 1 ── N tasks | 一個目標包含多個任務；刪除目標時，一併刪除其任務 |
| goals 1 ── N ai_generation_logs | 每次呼叫 AI 留一筆紀錄，用來統計成功率與錯誤原因（選用） |

## 與畫面的對應

| 畫面 | 使用的欄位 |
|---|---|
| 新增目標頁 | goals：title、description、target_date、weekly_hours |
| AI 任務預覽頁 | tasks：title、description、priority、due_date、estimated_minutes、sort_order、link；goals：ai_summary |
| 目標詳情頁 | goals 全部；tasks：status、priority、due_date、estimated_minutes、link（開始任務、加入 Google 日曆） |
| 首頁／進度分析頁 | tasks：status、due_date、completed_at、updated_at（計算完成率、逾期數、每週完成數、需要注意的任務） |
| 我的目標（搜尋） | goals、tasks：title、description |

## 設計決策

1. **逾期不另存欄位**：「逾期」= 狀態不是 completed 且 `due_date` 早於今天，查詢時即時計算，避免資料不一致。
2. **完成率不另存欄位**：由已完成任務數 ÷ 任務總數即時計算；總數為 0 時顯示 0%。
3. **`source` 欄位**：區分 AI 產生或手動新增的任務，期末可分析「AI 建議被採用的比例」。
4. **AI 的假設（assumptions）不存入資料庫**：只在預覽頁讓使用者確認，確認後就不再需要。
5. **`completed_at`**：標記完成時寫入、重新開啟時清空，用來畫「每週完成數」長條圖。
6. **不建 AI 紀錄表**：一般使用者不需要看 AI 呼叫紀錄；切換模型的原因寫在伺服器記錄中，方便除錯，也讓資料庫保持簡單。
7. **`link` 只存 http/https 網址**：由 API 驗證，避免 `javascript:` 之類的危險連結被點擊執行。
