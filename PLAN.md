# PLAN：借鏡 SentriPet 的額度來源與用完預測（建立於 2026-12-06 13:37 UTC+8）

## 任務

- [x] 1. Claude 狀態列實際寫出額度檔（修正讀取端一直讀不到的死路徑）
  - 內容：`~/.claude/statusline-wrapper.sh` 原本那次 `jq` 呼叫多輸出一行 `{"rate_limits":…}`，
    有額度時以 bash 內建 `printf >` 寫入 `~/.claude/cache/last_statusline_payload.json`（不多開子行程，維持 1 秒內）；
    `name`／`usage` 改為逐行解析，避免第三行混進 usage。
  - 相關檔案：`~/.claude/statusline-wrapper.sh`（KEEP_LOCAL，各機自管）、`src/monitor/log_watcher.py:292`（讀取端，不改）
  - 驗收方式：`bash -n ~/.claude/statusline-wrapper.sh`；以假 HOME 餵含 `rate_limits` 的 JSON，確認輸出不變且額度檔內容為
    `{"rate_limits":{...}}`；不含 `rate_limits` 時不寫檔；`py -3.13 test_monitor.py`（既有 Claude payload 測試）通過。

- [x] 2. Codex 改用官方 `codex app-server` 的 `account/rateLimits/read`（預設關閉）
  - 內容：新模組 `src/monitor/codex_app_server.py`：只找原生 `codex.exe`（不走 `.cmd` 包裝，避免主控台視窗），
    以 `CREATE_NO_WINDOW` 執行 `codex app-server`，JSON-RPC `initialize` ➔ `initialized` ➔ `account/rateLimits/read`，
    逾時 10 秒即終止；依 `windowDurationMins`（≤ 300 為 5 小時，其餘為長週期）套用到 `CodexQuotaState`，並帶出 `planType`、credits。
    背景執行緒每 300 秒查一次，結果存成快照，由 `LogWatcher.check_updates()` 在本機紀錄之後套用（較新才覆蓋）。
    設定鍵 `codex_app_server_enabled`，預設 `False`。
  - 相關檔案：`src/monitor/codex_app_server.py`（新）、`src/monitor/log_watcher.py`、`src/main.py`、`src/config.py`、`test_monitor.py`
  - 驗收方式：`py -3.13 test_monitor.py` 新測試通過（解析 2026-12-06 實測回應格式、找不到原生 exe 時回傳 None、
    設定關閉時不啟動執行緒）；實機呼叫一次確認取得 `usedPercent`。

- [x] 3. 用完預測與提醒
  - 內容：新模組 `src/monitor/forecast.py`：記錄各額度（剩餘 %、時間）樣本，取最近 1 小時（長週期取 6 小時）的消耗速度推算用完時間；
    剩餘 % 上升（額度重置）時清掉舊樣本；速度 ≤ 0 或重置前用不完則不預測。系統匣提示加上「≈HH:MM 用完」；
    預測 45 分鐘內用完時通知一次（同一額度週期只通知一次）。
  - 相關檔案：`src/monitor/forecast.py`（新）、`src/main.py`、`test_monitor.py`
  - 驗收方式：`py -3.13 test_monitor.py` 新測試通過（等速消耗推算正確、重置後清樣本、速度 0 不預測、超過重置時間不預測、45 分鐘提醒只觸發一次）。

## 假設

- 第 1 項：Claude 額度改由狀態列寫檔，不實作 SentriPet 的「設定頁一鍵連接／中斷狀態列」（你的狀態列是自訂 wrapper，自動改寫 settings.json 風險較高）。
- 第 2 項預設關閉：使用者明確表示啟動外部程式「太影響操作」；app-server 是否會啟動子程序（可能跳視窗）未能在自動模式驗證，需人工確認後再開啟。
- 第 2 項：實測（2026-12-06）此帳號只回傳 `primary`，`windowDurationMins` 為 43200（30 天）、無 `secondary`，故以視窗長度而非 primary／secondary 決定對應欄位。
- 第 3 項：樣本只存在記憶體，程式重開後需累積一段時間才有預測。
- 第 3 項：`main.py` 內的整合（系統匣提示、通知）未實際啟動 GUI 驗證：啟動主程式會碰到單一執行個體鎖與使用者正在執行的監控程式；
  已以 pyflakes 確認無未定義名稱，預測邏輯由單元測試涵蓋。重啟監控程式後請確認系統匣提示與通知。
- 不處理 SentriPet 的其他項目（快用掉提醒、系統匣 % 圖示、usage.json、勿擾、清單資料化），留待之後決定。

## 踩坑備忘

- `~/.claude/statusline-wrapper.sh` 也從未寫出 `last_statusline_payload.json`，與 agy 相同的死路徑（讀取端寫好、寫入端沒做）。
- `shutil.which("codex")` 找到的是 `~/.gemini/antigravity-cli/bin/codex.CMD`（先跑 `node aisop.js` 再 `call` npm 的 `codex.cmd`），
  經由 cmd 執行 app-server 15 秒無回應；直接執行
  `%APPDATA%\npm\node_modules\@openai\codex\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\bin\codex.exe` 1.4 秒取得結果。
