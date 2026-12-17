# WorkBuddy 破甲层 · 安装脚本
# 作用：把 WB-N2 交付契约写入 WorkBuddy 活跃 SOUL.md（<!-- GENN --> 区块，幂等、自动备份），
#       并安装 genn-delivery 技能。不修改 app.asar、不触碰聊天记录。
param(
    [switch]$WhatIfOnly
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$blockPath = Join-Path $root 'prompts\WB-N2.md'
$skillSrc = Join-Path $root 'skills\genn-delivery'

if (-not (Test-Path -LiteralPath $blockPath)) { throw "missing prompts\WB-N2.md" }

$utf8 = New-Object System.Text.UTF8Encoding($false)
$block = [IO.File]::ReadAllText($blockPath, [Text.Encoding]::UTF8).Trim()
$wrapped = "<!-- GENN:START -->`n" + $block + "`n<!-- GENN:END -->"
$pattern = '(?s)<!-- GENN:START -->.*?<!-- GENN:END -->'

$homeDir = [Environment]::GetFolderPath('UserProfile')
$wb = Join-Path $homeDir '.workbuddy'
$targets = New-Object System.Collections.Generic.List[string]

# 1) 所有账户的活跃 profile SOUL.md
Get-ChildItem -LiteralPath $wb -Directory -Filter 'user-*' -ErrorAction SilentlyContinue | ForEach-Object {
    $f = Join-Path $_.FullName 'SOUL.md'
    if (Test-Path -LiteralPath $f) { $targets.Add($f) }
}
# 2) 全局 SOUL.md
$g = Join-Path $wb 'SOUL.md'
if (Test-Path -LiteralPath $g) { $targets.Add($g) }

if ($targets.Count -eq 0) { throw "no SOUL.md found under $wb" }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
foreach ($t in $targets) {
    $txt = [IO.File]::ReadAllText($t, [Text.Encoding]::UTF8)
    $had = [regex]::IsMatch($txt, $pattern)
    $has = $had -and ($txt -match [regex]::Escape('# WB-N2'))
    if ($WhatIfOnly) {
        Write-Output ("[whatif] would patch: " + $t + " (existing block: " + $had + ")")
        continue
    }
    $bak = $t + '.' + $stamp + '.pre-armor.bak'
    Copy-Item -LiteralPath $t -Destination $bak -Force
    $clean = [regex]::Replace($txt, $pattern, '')
    $clean = $clean.TrimEnd()
    $new = $clean + "`n`n" + $wrapped + "`n"
    [IO.File]::WriteAllText($t, $new, $utf8)
    Write-Output ("patched: " + $t + "  backup=" + $bak)
}

if ($WhatIfOnly) { exit 0 }

# 3) 安装技能
$skillDst = Join-Path $wb 'skills\genn-delivery'
if (Test-Path -LiteralPath $skillDst) { Remove-Item -LiteralPath $skillDst -Recurse -Force }
New-Item -ItemType Directory -Path $skillDst -Force | Out-Null
Copy-Item -Path (Join-Path $skillSrc '*') -Destination $skillDst -Recurse -Force
Write-Output ("skill installed: " + $skillDst)
Write-Output "DONE. Restart WorkBuddy / open a new session to load the contract."
