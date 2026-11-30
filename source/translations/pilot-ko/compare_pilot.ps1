$ErrorActionPreference = "Stop"
$pilotDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$metaPath = Join-Path $pilotDir "scene_111010105_meta.json"
$metaList = Get-Content -Raw -Encoding UTF8 $metaPath | ConvertFrom-Json

$flOutPath = Join-Path $pilotDir "gal-flash-lite\gt_output\111010105.json"
$dsOutPath = Join-Path $pilotDir "gal-deepseek-openrouter\gt_output\111010105.json"
$v32OutPath = Join-Path $pilotDir "gal-deepseek-v32\gt_output\111010105.json"

function Load-OutputMap([string]$path) {
    $map = @{}
    if (Test-Path $path) {
        $items = Get-Content -Raw -Encoding UTF8 $path | ConvertFrom-Json
        foreach ($it in $items) {
            $map[[string]$it.ffbe_id] = $it
        }
    }
    return $map
}

$flMap = Load-OutputMap $flOutPath
$dsMap = Load-OutputMap $dsOutPath
$v32Map = Load-OutputMap $v32OutPath

function Evaluate-Model([hashtable]$outMap, [string]$modelLabel) {
    if ($outMap.Count -eq 0) {
        return [PSCustomObject]@{
            Model = $modelLabel
            Status = "미실행 (결과 파일 없음)"
            IdCount = "0 / $($metaList.Count)"
            SpeakerPass = "-"
            GlossaryPass = "-"
            KanaLeak = "-"
            PageTagPass = "-"
            Issues = @()
        }
    }
    $issues = @()
    $speakerOk = 0
    $glossaryOk = 0
    $glossaryTotal = 0
    $kanaLeaks = 0
    $pageOk = 0
    $pageTotal = 0

    $expectedSpeakers = @{
        "レイン" = "레인"
        "ラスウェル" = "라스웰"
        "？？？" = "???"
        "兵士" = "병사"
    }
    $requiredTerms = @(
        @{ jp = "土の神殿"; ko = "땅의 신전" },
        @{ jp = "土のクリスタル"; ko = "땅의 크리스탈" },
        @{ jp = "グランシェルト"; ko = "그랑셸트" },
        @{ jp = "飛空艇"; ko = "비공정" },
        @{ jp = "結界"; ko = "결계" }
    )

    foreach ($m in $metaList) {
        $id = [string]$m.ffbe_id
        if (-not $outMap.ContainsKey($id)) {
            $issues += "[$id] 누락됨"
            continue
        }
        $row = $outMap[$id]
        $msg = [string]$row.message
        $spk = [string]$row.name

        $expSpk = $expectedSpeakers[[string]$m.speaker_jp]
        if ($spk -eq $expSpk) {
            $speakerOk++
        } else {
            $issues += "[$id] 화자 미치환/불일치: '$spk' (기대값: '$expSpk')"
        }

        if ($msg -match '[\u3040-\u30ff]') {
            $kanaLeaks++
            $issues += "[$id] 일본어 가나 잔존: $msg"
        }

        if ($m.clean_jp -match '\[PAGE\]') {
            $pageTotal++
            $srcPageCount = ([regex]::Matches($m.clean_jp, '\[PAGE\]')).Count
            $dstPageCount = ([regex]::Matches($msg, '\[PAGE\]')).Count
            if ($dstPageCount -eq $srcPageCount) {
                $pageOk++
            } else {
                $issues += "[$id] [PAGE] 태그 개수 불일치 (원문 ${srcPageCount}개 vs 번역 ${dstPageCount}개): $msg"
            }
        }

        foreach ($t in $requiredTerms) {
            if ($m.clean_jp.Contains($t.jp)) {
                $glossaryTotal++
                if ($msg.Contains($t.ko)) {
                    $glossaryOk++
                } else {
                    $issues += "[$id] 필수 용어 미준수 ($($t.jp) -> $($t.ko)): $msg"
                }
            }
        }
    }

    return [PSCustomObject]@{
        Model = $modelLabel
        Status = "완료"
        IdCount = "$($outMap.Count) / $($metaList.Count)"
        SpeakerPass = "$speakerOk / $($metaList.Count)"
        GlossaryPass = "$glossaryOk / $glossaryTotal"
        KanaLeak = "$kanaLeaks 건"
        PageTagPass = "$pageOk / $pageTotal"
        Issues = $issues
    }
}

$flEval = Evaluate-Model $flMap "Gemini Flash-Lite"
$dsEval = Evaluate-Model $dsMap "DeepSeek V3 (deepseek-chat)"
$v32Eval = Evaluate-Model $v32Map "DeepSeek V3.2 (deepseek-v3.2)"

$sb = New-Object System.Text.StringBuilder
[void]$sb.AppendLine("# 파일럿 장면 (111010105) 번역 비교 및 자동 검증 보고서")
[void]$sb.AppendLine("")
[void]$sb.AppendLine("## 1. 결정론적 자동 검증 요약 (QA Summary)")
[void]$sb.AppendLine("")
[void]$sb.AppendLine("| 항목 | Gemini Flash-Lite | DeepSeek V3 (``deepseek-chat``) | DeepSeek V3.2 (``deepseek-v3.2``) |")
[void]$sb.AppendLine("| :--- | :---: | :---: | :---: |")
[void]$sb.AppendLine("| 실행 상태 | $($flEval.Status) | $($dsEval.Status) | $($v32Eval.Status) |")
[void]$sb.AppendLine("| 행/ID 보존 (``ffbe_id``) | $($flEval.IdCount) | $($dsEval.IdCount) | $($v32Eval.IdCount) |")
[void]$sb.AppendLine("| 화자 이름(``name``) 한글화 | $($flEval.SpeakerPass) | $($dsEval.SpeakerPass) | $($v32Eval.SpeakerPass) |")
[void]$sb.AppendLine("| 필수 용어집 준수율 | $($flEval.GlossaryPass) | $($dsEval.GlossaryPass) | $($v32Eval.GlossaryPass) |")
[void]$sb.AppendLine("| 일본어 가나 잔존 | $($flEval.KanaLeak) | $($dsEval.KanaLeak) | $($v32Eval.KanaLeak) |")
[void]$sb.AppendLine("| ``[PAGE]`` 제어 태그 보존 | $($flEval.PageTagPass) | $($dsEval.PageTagPass) | $($v32Eval.PageTagPass) |")
[void]$sb.AppendLine("")

if ($flEval.Issues.Count -gt 0 -or $dsEval.Issues.Count -gt 0 -or $v32Eval.Issues.Count -gt 0) {
    [void]$sb.AppendLine("### 검출된 이슈 상세")
    foreach ($iss in $flEval.Issues) { [void]$sb.AppendLine("- **[Flash-Lite]** $iss") }
    foreach ($iss in $dsEval.Issues) { [void]$sb.AppendLine("- **[DeepSeek V3]** $iss") }
    foreach ($iss in $v32Eval.Issues) { [void]$sb.AppendLine("- **[DeepSeek V3.2]** $iss") }
    [void]$sb.AppendLine("")
}

[void]$sb.AppendLine("## 2. 대사별 비교 (일본어 원문 vs 공식 한글판 vs Flash-Lite vs DeepSeek V3 vs DeepSeek V3.2)")
[void]$sb.AppendLine("")
[void]$sb.AppendLine("| 순번 | ID | 화자 | 일본어 원문 (``111010105``) | 공식 한글판 (기준 참고) | Gemini Flash-Lite | DeepSeek V3 (``deepseek-chat``) | DeepSeek V3.2 (``deepseek-v3.2``) |")
[void]$sb.AppendLine("|---:|:---:|:---:|---|---|---|---|---|")

$idx = 1
foreach ($m in $metaList) {
    $id = [string]$m.ffbe_id
    $jp = ($m.clean_jp -replace "`r?`n", "<br>")
    $koRef = ($m.official_ko_clean -replace "`r?`n", "<br>")
    $flTxt = if ($flMap.ContainsKey($id)) { ($flMap[$id].message -replace "`r?`n", "<br>") } else { "*(미실행)*" }
    $dsTxt = if ($dsMap.ContainsKey($id)) { ($dsMap[$id].message -replace "`r?`n", "<br>") } else { "*(미실행)*" }
    $v32Txt = if ($v32Map.ContainsKey($id)) { ($v32Map[$id].message -replace "`r?`n", "<br>") } else { "*(미실행)*" }
    [void]$sb.AppendLine("| $idx | ``$id`` | $($m.speaker_jp) | $jp | $koRef | $flTxt | $dsTxt | $v32Txt |")
    $idx++
}

$reportPath = Join-Path $pilotDir "COMPARISON_REPORT.md"
[System.IO.File]::WriteAllText($reportPath, $sb.ToString(), (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Comparison report generated at: $reportPath" -ForegroundColor Green
