# AI Quota Monitor (`ai-quota-monitor`) v2.3.0

專為 **Antigravity (AGY)**、**Claude Code CLI**、**GitHub Copilot** 與 **OpenAI Codex**（並支援 **T3 Code** 即時快取同步）打造的跨 CLI 桌面懸浮配額與 Token 成本監控工具。提供兩種可隨時切換的視覺風格：**瑞士極簡深鈦 HUD (`Obsidian`)** 與 **日系復古票券卡片 (`Retro Ticket`)**。

---

## 核心功能亮點

### 1. 雙主題切換：深鈦極簡 HUD ⇄ 日系復古票券卡片 (`src/ui/ticket_card.py`)
- **膠囊主畫面 (Top Pill HUD，36px 緊湊高度)**：
  - 顯示當前選定 CLI 的微標籤與數值（如 `GEMINI: 98.0%`、`CLAUDE: 94.0%`、`COPILOT: 85.0%`、`CODEX: 87.0%`）及重置倒數。
  - 支援一鍵切換 CLI、展開／收合抽屜、右鍵與系統匣選單即時切換主題 (`HUD VIEW` ⇄ `TICKET VIEW`)。
- **日系復古票券卡片 (`Retro Ticket`)**：
  - 暖米紙張質感 (`#F4F1E8`)、細黑格線、編號徽章、右側粗白圓環進度條與每週／7 天額度進度條。
  - **四隻 60fps 6 格原版像素動態吉祥物**（散步、打哈欠、眨眼、點擊台詞氣泡，並依剩餘額度 % 數切換心情與專屬動作）：
    - `01` **可愛龍席 · GEMINI**：散步、打哈欠、鼓腮吸氣 → 噴火 (`src/assets/mascots/gemini_dragon*.png`)
    - `02` **暖橘貓席 · CLAUDE**：散步、舉爪打哈欠、喝熱茶冒煙 (`src/assets/mascots/claude_cat*.png`)
    - `03` **海藍章魚席 · COPILOT**：觸手步行、打哈欠、吹泡泡 (`src/assets/mascots/copilot_octo*.png`)
    - `04` **翠綠柴犬席 · CODEX**：搖尾踏步、趴地打哈欠、開心吐舌搖尾 (`src/assets/mascots/codex_shiba*.png`)

### 2. 四大多 CLI 即時配額與本機 30 天用量統計 (`src/monitor/`)
- **Antigravity (AGY)**：背景無黑窗執行 `agy -p /usage`（`CREATE_NO_WINDOW` + `SW_HIDE`）並即時讀取 `~/.gemini/antigravity-cli/last_statusline_payload.json` 與 `~/.t3/caches/antigravity.json`。
- **Claude Code CLI**：支援直接讀取 `~/.claude/cache/last_statusline_payload.json`、`~/.t3/caches/claudeAgent.json`（5 小時與 7 天訂閱視窗）及 `~/.claude/projects/` 對話紀錄。
- **OpenAI Codex**：自動讀取 `~/.codex/sessions/**/*.jsonl` 的 `rate_limits` 與 `~/.t3/caches/codex.json`。
- **GitHub Copilot**：監控 Premium 請求額度與滾動速率限制，並支援手動貼上備援同步。
- **今天 / 昨天 / 近 30 天帳本**：自動累計本機各 CLI 的 Token 消耗、繪製 30 天迷你長條圖並估算等值 API 成本（USD）。

### 3. 快速啟動與流暢體驗
- 啟動時立即顯示懸浮視窗，30 天歷史紀錄掃描於背景執行緒非同步補齊，吉祥物多幀動作圖採延遲載入 (`Lazy Load`)。

---

## 專案架構

```text
ai-quota-monitor/
├── requirements.txt               # PySide6, watchdog 依賴清單
├── run.bat                        # Windows 啟動腳本
├── create_desktop_shortcut.bat    # 一鍵建立桌面捷徑批次檔
├── create_desktop_shortcut.ps1    # 桌面捷徑 PowerShell 腳本
├── generate_app_icon.py           # 專屬高解析度圖示生成腳本
├── test_monitor.py                # 自動化測試套件 (100% 通過)
├── README.md                      # 說明文件
└── src/
    ├── assets/
    │   ├── app.ico                # 多尺寸 Windows 圖示
    │   ├── icon.png               # 256x256 高解析度 PNG
    │   └── mascots/               # 4 隻吉祥物原圖與 6 格逐格精靈圖
    ├── config.py                  # Multi-CLI 設定、定價與 30 天用量帳本
    ├── main.py                    # 程式入口、AlertManager、系統匣與快速啟動
    ├── monitor/
    │   ├── adaptive_poller.py     # 背景自適應輪詢引擎
    │   ├── cli_runner.py          # 無視窗背景執行 agy -p /usage
    │   ├── log_watcher.py         # 即時檔案監控與 T3 / Statusline 同步
    │   ├── multi_cli_parser.py    # AGY, Copilot, Claude Code, Codex 資料模型與解析器
    │   ├── quota_parser.py        # 向後相容導出模組
    │   └── token_parser.py        # JSONL 解析、TPM 計算、SessionTokenStats
    └── ui/
        ├── floating_capsule.py    # 36px 膠囊 HUD、動態抽屜卡片、UsageSyncDialog
        ├── style.py               # Obsidian Titanium 深鈦 HUD 樣式表
        ├── ticket_card.py         # 日系復古票券卡片與 60fps 動態吉祥物元件
        └── widgets.py             # CircularProgressRing, GlowingPulseDot, MiniSparkline
```

---

## 執行與測試

### 安裝依賴
```cmd
pip install -r requirements.txt
```

### 一鍵建立桌面捷徑
```cmd
create_desktop_shortcut.bat
```

### 啟動程式
```cmd
run.bat
```
或直接雙擊桌面上的 **「AI Quota Monitor」** 捷徑圖示。

### 執行完整測試套件
```cmd
python test_monitor.py
```
