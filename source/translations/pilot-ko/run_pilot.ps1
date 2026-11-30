param(
    [ValidateSet("flash-lite", "deepseek", "both")]
    [string]$Target = "both",
    [string]$OpenRouterKey = $env:OPENROUTER_API_KEY
)

$ErrorActionPreference = "Stop"
$pilotDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$rootDir = Split-Path -Parent (Split-Path -Parent $pilotDir)
$backendExe = "D:\Util\GalTransl_8.5.0_win-portable\GalTransl_8.5.0_win\backend\galtransl_backend.exe"

function Run-GalProject([string]$projPath, [string]$label) {
    Write-Host "=== Running GalTransl 8.5.0 for [$label] ===" -ForegroundColor Cyan
    $cacheDir = Join-Path $projPath "transl_cache"
    if (Test-Path $cacheDir) {
        Remove-Item -Recurse -Force $cacheDir
    }
    & $backendExe -p $projPath -t ForGal-markdown
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "GalTransl exited with code $LASTEXITCODE for $label"
    }
}

if ($Target -in @("deepseek", "both")) {
    $dsProj = Join-Path $pilotDir "gal-deepseek-openrouter"
    $cfgPath = Join-Path $dsProj "config.yaml"
    $cfgText = [System.IO.File]::ReadAllText($cfgPath, [System.Text.Encoding]::UTF8)
    if ($OpenRouterKey -and $OpenRouterKey.Trim() -ne "") {
        # Inject key temporarily in memory, run, and restore placeholder so secrets are never persisted
        $updated = $cfgText -replace 'token:\s*REPLACE_WITH_OPENROUTER_API_KEY', "token: $($OpenRouterKey.Trim())"
        try {
            [System.IO.File]::WriteAllText($cfgPath, $updated, (New-Object System.Text.UTF8Encoding($false)))
            Run-GalProject $dsProj "DeepSeek (OpenRouter)"
        } finally {
            [System.IO.File]::WriteAllText($cfgPath, $cfgText, (New-Object System.Text.UTF8Encoding($false)))
        }
    } elseif ($cfgText -match 'REPLACE_WITH_OPENROUTER_API_KEY') {
        Write-Warning "OpenRouter API Key is not set. Set `$env:OPENROUTER_API_KEY or pass -OpenRouterKey."
    } else {
        Run-GalProject $dsProj "DeepSeek (OpenRouter)"
    }
}

if ($Target -in @("flash-lite", "both")) {
    $flProj = Join-Path $pilotDir "gal-flash-lite"
    Run-GalProject $flProj "Gemini Flash-Lite (KeyRouter)"
}

& (Join-Path $pilotDir "compare_pilot.ps1")
