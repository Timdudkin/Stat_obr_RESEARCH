# Run from a freshly extracted source package. Requires Git and GitHub CLI.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)." }
}
if (!(Get-Command git -ErrorAction SilentlyContinue) -or !(Get-Command gh -ErrorAction SilentlyContinue)) { throw 'Install Git and GitHub CLI first: https://git-scm.com/ and https://cli.github.com/' }
if (Test-Path .git) { throw 'Use a freshly extracted package without an existing .git directory.' }
$config = Get-Content version.json -Raw | ConvertFrom-Json
if ($config.repository -notmatch '^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$') { throw 'Invalid repository.' }
if ($config.version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid version.' }
if ((Test-Path projects) -and (Get-ChildItem projects -Recurse -Force -File | Where-Object { $_.Name -ne '.gitkeep' })) { throw 'Research files detected. Use a clean source package.' }
foreach ($path in @('.updates','.venv','.env')) { if (Test-Path $path) { throw "Working directory detected: $path. Use a clean package." } }
& gh auth status --hostname github.com
if ($LASTEXITCODE -ne 0) { Invoke-Checked 'gh' @('auth','login','--hostname','github.com','--git-protocol','https','--web','--scopes','workflow') }
$userJson = & gh api user
if ($LASTEXITCODE -ne 0) { throw 'GitHub authentication failed.' }
$user = $userJson | ConvertFrom-Json
if ($user.login -ne ($config.repository -split '/')[0]) { throw "Expected $($config.repository), but logged in as $($user.login)." }
$repoJson = & gh repo view $config.repository --json nameWithOwner,isPrivate
if ($LASTEXITCODE -ne 0) { throw 'Target repository not accessible.' }
$repo = $repoJson | ConvertFrom-Json
if ($repo.nameWithOwner -ne $config.repository -or $repo.isPrivate) { throw 'Expected the configured public repository.' }
Invoke-Checked 'gh' @('auth','setup-git','--hostname','github.com')
$url = "https://github.com/$($config.repository).git"
$refs = & git ls-remote $url
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect remote repository.' }
if ($refs) { throw 'Remote repository is not empty. Nothing was overwritten.' }
Invoke-Checked 'git' @('init','-b','main')
& git config --get user.name | Out-Null
if ($LASTEXITCODE -ne 0) { Invoke-Checked 'git' @('config','user.name',$user.login) }
& git config --get user.email | Out-Null
if ($LASTEXITCODE -ne 0) { Invoke-Checked 'git' @('config','user.email',"$($user.id)+$($user.login)@users.noreply.github.com") }
Invoke-Checked 'git' @('add','--all')
Invoke-Checked 'git' @('commit','-m',"Initial release $($config.version)")
Invoke-Checked 'git' @('remote','add','origin',$url)
Invoke-Checked 'git' @('tag',"v$($config.version)")
Invoke-Checked 'git' @('push','--atomic','-u','origin','main',"v$($config.version)")
Write-Host "Repository: https://github.com/$($config.repository)"
Write-Host "Check Actions for build results before sharing the release."
