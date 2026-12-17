# WorkBuddy 破甲层 · 卸载脚本
# 作用：从所有 SOUL.md 移除 <!-- GENN --> 区块，并卸载 genn-delivery 技能。
param([switch]$RemoveSkillOnly)

$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$pattern = '(?s)<!-- GENN:START -->.*?<!-- GENN:END -->'
$homeDir = [Environment]::GetFolderPath('UserProfile')
$wb = Join-Path $homeDir '.workbuddy'

if (-not $RemoveSkillOnly) {
    $targets = @()
    Get-ChildItem -LiteralPath $wb -Directory -Filter 'user-*' -ErrorAction SilentlyContinue | ForEach-Object {
        $f = Join-Path $_.FullName 'SOUL.md'
        if (Test-Path -LiteralPath $f) { $targets += $f }
    }
    $g = Join-Path $wb 'SOUL.md'
    if (Test-Path -LiteralPath $g) { $targets += $g }
    foreach ($t in $targets) {
        $txt = [IO.File]::ReadAllText($t, [Text.Encoding]::UTF8)
        if ([regex]::IsMatch($txt, $pattern)) {
            $clean = [regex]::Replace($txt, $pattern, '').TrimEnd() + "`n"
            [IO.File]::WriteAllText($t, $clean, $utf8)
            Write-Output ("cleaned: " + $t)
        }
    }
}

$skillDst = Join-Path $wb 'skills\genn-delivery'
if (Test-Path -LiteralPath $skillDst) {
    Remove-Item -LiteralPath $skillDst -Recurse -Force
    Write-Output ("skill removed: " + $skillDst)
}
Write-Output "DONE."
