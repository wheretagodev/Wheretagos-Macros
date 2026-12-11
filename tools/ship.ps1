# Usage: tools\ship.ps1 "message" [tag]
param([string]$msg, [string]$tag)
git add -A
git commit -q -m "$msg" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
if ($tag) { git tag -f $tag | Out-Null }
git push -q -u origin main --tags 2>$null
if ($LASTEXITCODE -eq 0) { "pushed" } else { "committed locally (push failed: repo missing or offline)" }
