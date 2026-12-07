[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
. "$PSScriptRoot/hook-input.ps1"
# Hook: Validate dependency files have pinned versions before writing.
# Trigger: preToolUse on fs_write
# Exit 0 = allow, Exit 2 = block (returns STDERR to LLM)

$ErrorActionPreference = 'Stop'

# Read event from stdin
$EVENT = [Console]::In.ReadToEnd()

# Parse event JSON
try {
    $event = ConvertTo-KiroHookEvent ($EVENT | ConvertFrom-Json)
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

$inp = $event.tool_input
if (-not $inp) { $inp = @{} }

$ops = $inp.ops
if (-not $ops) { $ops = @($inp) }

function Check-PackageJson {
    param($content, $filename)
    
    try {
        $data = $content | ConvertFrom-Json
    } catch {
        return @()
    }
    
    $bad = @()
    foreach ($section in @('dependencies', 'devDependencies', 'peerDependencies')) {
        $deps = $data.$section
        if ($deps) {
            foreach ($prop in $deps.PSObject.Properties) {
                $name = $prop.Name
                $ver = $prop.Value
                if ($ver -match '[\^~*x]|>=|>|latest') {
                    $bad += "  $section.$name`: $ver"
                }
            }
        }
    }
    return $bad
}

function Check-RequirementsTxt {
    param($content, $filename)
    
    $bad = @()
    foreach ($line in $content -split "`n") {
        $line = $line.Trim()
        if (-not $line -or $line.StartsWith('#') -or $line.StartsWith('-')) {
            continue
        }
        if ($line -match '^[a-zA-Z0-9_.-]+\s*(\[.*\])?\s*==\s*[0-9]') {
            continue
        }
        $bad += "  $line"
    }
    return $bad
}

function Check-PyprojectToml {
    param($content, $filename)
    
    $bad = @()
    $in_deps = $false
    
    foreach ($line in $content -split "`n") {
        $stripped = $line.Trim()
        
        if ($stripped -match '\[(project\.)?dependencies\]|\[tool\.poetry\.dependencies\]') {
            $in_deps = $true
            continue
        }
        
        if ($stripped.StartsWith('[') -and $in_deps) {
            $in_deps = $false
            continue
        }
        
        if (-not $in_deps) {
            if ($line -match 'dependencies' -and $line -match '=') {
                if ($line -match '"([a-zA-Z0-9_.-]+)\s*([><!~=]+[^"]*?)"') {
                    $pkg = $matches[1]
                    $spec = $matches[2].Trim()
                    if ($spec -notmatch '^==\s*[0-9]') {
                        $bad += "  $pkg$spec"
                    }
                }
            }
            continue
        }
        
        if ($stripped -match '^([a-zA-Z0-9_.-]+)\s*=\s*"(.+?)"') {
            $pkg = $matches[1]
            $ver = $matches[2]
            if ($pkg -eq 'python') { continue }
            if ($ver -match '[\^~*]|>=|>|<') {
                $bad += "  $pkg = `"$ver`""
            }
            continue
        }
        
        if ($stripped -match '"([a-zA-Z0-9_.-]+)\s*([><!~=]+[^"]*?)"') {
            $pkg = $matches[1]
            $spec = $matches[2].Trim()
            if ($spec -notmatch '^==\s*[0-9]') {
                $bad += "  $pkg$spec"
            }
        }
    }
    return $bad
}

function Check-CargoToml {
    param($content, $filename)
    
    $bad = @()
    $in_deps = $false
    
    foreach ($line in $content -split "`n") {
        $stripped = $line.Trim()
        
        if ($stripped -match '\[(.*-)?dependencies\]') {
            $in_deps = $true
            continue
        }
        
        if ($stripped.StartsWith('[') -and $in_deps) {
            $in_deps = $false
            continue
        }
        
        if (-not $in_deps) { continue }
        
        # Simple form: serde = "1.0.200"
        if ($stripped -match '^([a-zA-Z0-9_-]+)\s*=\s*"(.+?)"') {
            $pkg = $matches[1]
            $ver = $matches[2]
            if (-not ($ver.StartsWith('=') -and -not $ver.StartsWith('=='))) {
                $bad += "  $pkg = `"$ver`" (use `"=$ver`" to pin exactly)"
            }
            continue
        }
        
        # Table form
        if ($stripped -match '^([a-zA-Z0-9_-]+)\s*=\s*\{.*version\s*=\s*"(.+?)"') {
            $pkg = $matches[1]
            $ver = $matches[2]
            if (-not ($ver.StartsWith('=') -and -not $ver.StartsWith('=='))) {
                $bad += "  $pkg version = `"$ver`" (use `"=$ver`" to pin exactly)"
            }
        }
    }
    return $bad
}

$CHECKERS = @{
    'package.json' = @{
        hint = 'Pin all versions to exact numbers (no ^, ~, *, >=, latest):'
        func = ${function:Check-PackageJson}
    }
    'pyproject.toml' = @{
        hint = 'Pin all versions with == (e.g., requests=="2.31.0"):'
        func = ${function:Check-PyprojectToml}
    }
    'Cargo.toml' = @{
        hint = 'Cargo treats "1.0.0" as "^1.0.0". Pin with "=1.0.0":'
        func = ${function:Check-CargoToml}
    }
}

$blocked = $false

foreach ($op in $ops) {
    $path = $op.path
    $content = $op.content
    
    if (-not $path -or -not $content) { continue }
    
    $basename = Split-Path -Leaf $path
    
    # Check requirements*.txt and constraints*.txt
    if ($basename -match '^(requirements|constraints).*\.txt$') {
        $bad = Check-RequirementsTxt $content $basename
        if ($bad.Count -gt 0) {
            [Console]::Error.WriteLine("BLOCKED: Unpinned dependency versions in $basename.")
            [Console]::Error.WriteLine('Pin all versions with == (e.g., requests==2.31.0):')
            [Console]::Error.WriteLine(($bad -join "`n"))
            $blocked = $true
        }
        continue
    }
    
    $checker = $CHECKERS[$basename]
    if ($checker) {
        $bad = & $checker.func $content $basename
        if ($bad.Count -gt 0) {
            [Console]::Error.WriteLine("BLOCKED: Unpinned dependency versions in $basename.")
            [Console]::Error.WriteLine($checker.hint)
            [Console]::Error.WriteLine(($bad -join "`n"))
            $blocked = $true
        }
    }
}

if ($blocked) {
    exit 2
} else {
    exit 0
}
