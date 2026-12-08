# Submit a local task as a new branch and PR; never push main or publish releases.
$ErrorActionPreference = 'Stop'
function Run([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
}
function GitText([string[]]$Arguments) {
    $value = & git @Arguments
    if ($LASTEXITCODE -ne 0) { throw "git $($Arguments[0]) failed" }
    return $value
}
$repo='Timdudkin/Stat_obr_RESEARCH'
if (!(Get-Command git -ErrorAction SilentlyContinue) -or !(Get-Command gh -ErrorAction SilentlyContinue)) { throw 'Install Git and GitHub CLI (winget install Git.Git; winget install GitHub.cli), then reopen.' }
$scriptDir = if ($env:STOBR_SCRIPT_DIR) {$env:STOBR_SCRIPT_DIR} else {$PSScriptRoot}
$default = if (Test-Path (Join-Path $scriptDir '.git')) {$scriptDir} else {Split-Path -Parent $scriptDir}
if (!(Test-Path (Join-Path $default '.git'))) { $default = Join-Path $HOME 'Stat_obr_RESEARCH' }
$dir = Read-Host "Path to your edited Git clone [default: $default]"
if (!$dir) { $dir=$default }
if (!(Test-Path $dir)) { throw 'Clone the repository first: git clone https://github.com/Timdudkin/Stat_obr_RESEARCH.git' }
Push-Location $dir
try {
    $root = GitText @('rev-parse','--show-toplevel'); Set-Location $root
    $url = GitText @('remote','get-url','origin')
    if ($url -notmatch '^(https://github\.com/|git@github\.com:)Timdudkin/Stat_obr_RESEARCH(\.git)?$') { throw 'Wrong origin; use the official shared repository.' }
    foreach ($state in @('MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','rebase-merge','rebase-apply')) {
        $path=GitText @('rev-parse','--git-path',$state)
        if (Test-Path $path) { throw 'Finish the existing Git operation first.' }
    }
    & gh auth status --hostname github.com
    if ($LASTEXITCODE -ne 0) { Run 'gh' @('auth','login','--hostname','github.com','--git-protocol','https','--web') }
    $login = & gh api user --jq .login
    if ($LASTEXITCODE -ne 0 -or $login -notmatch '^[A-Za-z0-9-]+$') { throw 'GitHub authentication failed.' }
    Run 'gh' @('auth','setup-git','--hostname','github.com')
    Run 'git' @('fetch','origin','main')
    $title = Read-Host 'Short task title for Pull Request'
    if ([string]::IsNullOrWhiteSpace($title)) { throw 'Task title is required.' }
    $slug=($title.ToLowerInvariant() -replace '[^a-z0-9-]+','-').Trim('-')
    if (!$slug) {$slug='task'}
    if ($slug.Length -gt 40) {$slug=$slug.Substring(0,40)}
    $branch='feature/'+$login.ToLowerInvariant()+'-'+$slug+'-'+[guid]::NewGuid().ToString('N').Substring(0,8)
    Run 'git' @('switch','-c',$branch)
    Run 'git' @('add','--all')
    $files = @(GitText @('-c','core.quotePath=false','diff','--name-only','origin/main...HEAD'))
    # Include both the staged changes and any already-committed changes relative to main.
    $files += @(GitText @('-c','core.quotePath=false','diff','--name-only','--cached','origin/main'))
    $bad = $files | Where-Object {$_ -match '(^|/)(projects|\.venv|\.updates|node_modules|__pycache__|\.env[^/]*)(/|$)|\.(db|sqlite3?|parquet|pem|key|pfx|p12)$' }
    if ($bad) { $bad | Write-Host; throw 'Potential private data or credentials. Nothing pushed; inspect and unstage these files.' }
    Run 'git' @('diff','--cached','--check')
    Run 'git' @('diff','--cached','--stat','origin/main')
    Run 'git' @('status','--short')
    if ((Read-Host 'Review ALL changed files. Submit this branch and PR to main? Type YES') -cne 'YES') { throw 'Cancelled. Local changes remain in your new branch.' }
    & git diff --cached --quiet
    if ($LASTEXITCODE -eq 1) { Run 'git' @('commit','-m',$title) } elseif ($LASTEXITCODE -ne 0) { throw 'Unable to inspect staged changes.' }
    $ahead=GitText @('rev-list','--count','origin/main..HEAD')
    if ([int]$ahead -eq 0) { throw 'No commits to submit.' }
    Run 'git' @('push','-u','origin',"HEAD:refs/heads/$branch")
    Run 'gh' @('pr','create','--repo',$repo,'--base','main','--head',$branch,'--title',$title,'--body','Submitted from developer workstation. Review diff, test results, and compatibility before merging.')
    Write-Host "Branch: $branch. Pull Request created; main and releases untouched."
} finally { Pop-Location }
