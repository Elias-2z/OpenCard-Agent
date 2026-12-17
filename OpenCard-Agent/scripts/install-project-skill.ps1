[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$repositoryRoot = Split-Path -Parent $projectRoot
& git -C $repositoryRoot rev-parse --is-inside-work-tree | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Cannot locate the OpenCard Git repository.' }
$source = (Resolve-Path -LiteralPath (Join-Path $projectRoot 'skills/opencard-agent')).Path
$skillsRoot = Join-Path $repositoryRoot '.agents/skills'
$primary = Join-Path $skillsRoot 'opencard-agent'

if (Test-Path -LiteralPath (Join-Path $primary 'SKILL.md')) {
    Write-Output "Project skill is already available at $primary"
    return
}

# Windows checkouts may contain the Git symlink's text instead of a directory.
# Keep that tracked entry and link to the same authoritative source alongside it.
$entry = Join-Path $skillsRoot 'opencard-agent-windows'
if (Test-Path -LiteralPath $entry) {
    $item = Get-Item -LiteralPath $entry -Force
    if ($item.LinkType -ne 'Junction') {
        throw "The existing Windows skill entry is not a junction: $entry"
    }
    $actualTarget = [System.IO.Path]::GetFullPath(@($item.Target)[0])
    if (-not $actualTarget.Equals($source, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw 'The existing Windows skill junction points to a different source.'
    }
} else {
    New-Item -ItemType Directory -Path $skillsRoot -Force | Out-Null
    New-Item -ItemType Junction -Path $entry -Target $source | Out-Null
}

if (-not (Test-Path -LiteralPath (Join-Path $entry 'SKILL.md'))) {
    throw 'The Windows skill entry could not be read.'
}
Write-Output "Project skill is available at $entry"
