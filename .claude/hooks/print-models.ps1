$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$table = [string](Get-Content -Raw -Encoding UTF8 (Join-Path $env:CLAUDE_PROJECT_DIR '.claude\model-table.txt'))
@{ systemMessage = $table
   hookSpecificOutput = @{ hookEventName = 'SessionStart'; additionalContext = $table } } |
  ConvertTo-Json -Compress -Depth 4
