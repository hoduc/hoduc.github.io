param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Message
)

$ErrorActionPreference = "Stop"

# 1. Stage all changes and create the initial commit
git add -A
git commit -m $Message

# 2. Sync changelog from git history (now including the commit above)
python scripts/sync_git_changelog.py

# 3. Stage updated changelog files dynamically and amend the commit in place
git add posts.json index.html
if (Test-Path "posts") {
    git add posts/*.html
}
git commit --amend --no-edit

Write-Host "Committed and synced changelog in one step."
