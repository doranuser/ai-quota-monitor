# PowerShell script to create a Windows Desktop shortcut for AGY Token Monitor
# Zero-black-window launch via pythonw.exe with custom high-res app.ico

$ErrorActionPreference = "Stop"

$ProjectRoot = (Get-Item $PSScriptRoot).FullName
$IconPath = Join-Path $ProjectRoot "src\assets\app.ico"
$MainScript = Join-Path $ProjectRoot "src\main.py"
$DesktopPath = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopPath "AI Quota Monitor.lnk"
$LegacyShortcutPath = Join-Path $DesktopPath "Token Quota Monitor.lnk"
# 2026-12-06 改名（監控對象已不只 AGY）：舊捷徑直接改名沿用，不另建一份、也不刪檔
$RenamedFromPath = Join-Path $DesktopPath "AGY Quota Monitor.lnk"
if ((Test-Path $RenamedFromPath) -and -not (Test-Path $ShortcutPath)) {
    Rename-Item -LiteralPath $RenamedFromPath -NewName "AI Quota Monitor.lnk"
} elseif (Test-Path $RenamedFromPath) {
    Write-Host "[INFO] 桌面同時有舊的「AGY Quota Monitor」捷徑，可自行刪除" -ForegroundColor Yellow
}

# Locate pythonw.exe
# 不可只取 PATH 上第一個 python.exe：多版本並存時（如 PATH 為 3.12、PySide6 裝在 3.13）
# 捷徑會指向缺依賴的版本而無法啟動。依序檢查 py launcher 列出的直譯器與 PATH 上的 python，
# 取第一個能 import PySide6 與 watchdog 的版本。
$Candidates = @()
if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    $Candidates += (& py.exe -0p 2>$null) | ForEach-Object {
        if ($_ -match '([A-Za-z]:\\.*python\.exe)\s*$') { $Matches[1] }
    }
}
$Candidates += (Get-Command python.exe -All -ErrorAction SilentlyContinue).Source
$PythonExe = $null
foreach ($Candidate in ($Candidates | Where-Object { $_ } | Select-Object -Unique)) {
    & $Candidate -c "import PySide6, watchdog" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $PythonExe = $Candidate
        break
    }
}
if (-not $PythonExe) {
    Write-Host "[WARN] 找不到已安裝 PySide6 與 watchdog 的 Python，改用 PATH 上的 python.exe（請先 pip install -r requirements.txt）" -ForegroundColor Yellow
    $PythonExe = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
    if (-not $PythonExe) {
        $PythonExe = "python.exe"
    }
}

$PythonwExe = $PythonExe -replace 'python\.exe$', 'pythonw.exe'
if (-not (Test-Path $PythonwExe)) {
    $PythonwExe = $PythonExe
}

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host " AI Quota Monitor - 建立桌面捷徑 (Desktop Shortcut) " -ForegroundColor Green
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "• 專案目錄: $ProjectRoot"
Write-Host "• 執行程式: $PythonwExe"
Write-Host "• 啟動腳本: $MainScript"
Write-Host "• 圖示檔案: $IconPath"
Write-Host "• 捷徑位置: $ShortcutPath"

# Create or refresh the canonical shortcut and any existing legacy shortcut.
$WshShell = New-Object -ComObject WScript.Shell
$ShortcutPaths = @($ShortcutPath)
if (Test-Path $LegacyShortcutPath) {
    $ShortcutPaths += $LegacyShortcutPath
}

foreach ($Path in $ShortcutPaths) {
    $Shortcut = $WshShell.CreateShortcut($Path)
    $Shortcut.TargetPath = $PythonwExe
    $Shortcut.Arguments = "`"$MainScript`""
    $Shortcut.WorkingDirectory = $ProjectRoot
    $Shortcut.Description = "AI Quota Monitor - Multi-CLI Quota & Token Monitor HUD"

    if (Test-Path $IconPath) {
        $Shortcut.IconLocation = "$IconPath,0"
    }

    $Shortcut.Save()
}

Write-Host "--------------------------------------------------" -ForegroundColor Cyan
Write-Host "捷徑已成功建立在桌面: $ShortcutPath" -ForegroundColor Green
Write-Host "現在您可以直接雙擊桌面上的「AI Quota Monitor」圖示啟動監控！" -ForegroundColor Yellow
Write-Host "==================================================" -ForegroundColor Cyan
