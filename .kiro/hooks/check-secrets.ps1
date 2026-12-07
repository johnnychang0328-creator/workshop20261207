[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
. "$PSScriptRoot/hook-input.ps1"
# Hook: Block writes containing secrets (API keys, private keys, tokens).
# Trigger: preToolUse on fs_write
# Exit 0 = allow, Exit 2 = block (returns STDERR to LLM)

$ErrorActionPreference = 'Stop'

$EVENT = [Console]::In.ReadToEnd()

try {
    $event = ConvertTo-KiroHookEvent ($EVENT | ConvertFrom-Json)
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

$ALLOWLISTED_EXTENSIONS = @('.md', '.example', '.sample', '.template')
$ALLOWLISTED_LINE_PATTERN = 'EXAMPLE|PLACEHOLDER|<your-|TODO|xxx|changeme'

$SECRET_PATTERNS = @(
    @{
        name = 'AWS Access Key'
        pattern = 'AKIA[0-9A-Z]{16}'
    },
    @{
        name = 'AWS Secret Key'
        pattern = '(?:aws_secret_access_key|secret_access_key|AWS_SECRET)\s*[:=]\s*["\'']?[A-Za-z0-9/+=]{40}'
    },
    @{
        name = 'Private Key'
        pattern = '-----BEGIN\s+(?:RSA\s+|EC\s+|DSA\s+|OPENSSH\s+)?PRIVATE\s+KEY-----'
    },
    @{
        name = 'GitHub Token'
        pattern = 'gh[ps]_[a-zA-Z0-9]{36,}'
    },
    @{
        name = 'Slack Token'
        pattern = 'xox[bpras]-[a-zA-Z0-9\-]+'
    },
    @{
        name = 'Generic API Key'
        pattern = 'api[_\-]?key\s*[:=]\s*["\'']+[a-zA-Z0-9]{20,}["\'']+' 
    },
    @{
        name = 'Generic Token'
        pattern = '(?:auth_token|access_token|bearer)\s*[:=]\s*["\'']+[a-zA-Z0-9_\-\.]{20,}["\'']+' 
    }
)

$inp = $event.tool_input
if (-not $inp) { $inp = @{} }

$ops = $inp.ops
if (-not $ops) { $ops = @($inp) }

$blocked = $false

foreach ($op in $ops) {
    $path = $op.path
    $content = $op.content
    
    if (-not $path -or -not $content) { continue }
    
    $ext = [System.IO.Path]::GetExtension($path).ToLower()
    if ($ALLOWLISTED_EXTENSIONS -contains $ext) { continue }
    
    $findings = @()
    $line_num = 0
    
    foreach ($line in $content -split "`n") {
        $line_num++
        
        if ($line -match $ALLOWLISTED_LINE_PATTERN) { continue }
        
        foreach ($secret in $SECRET_PATTERNS) {
            if ($line -match $secret.pattern) {
                $preview = $line.Trim()
                if ($preview.Length -gt 80) {
                    $preview = $preview.Substring(0, 80)
                }
                $findings += "  line $line_num`: $($secret.name) — $preview"
                break
            }
        }
    }
    
    if ($findings.Count -gt 0) {
        $basename = Split-Path -Leaf $path
        [Console]::Error.WriteLine("BLOCKED: Potential secrets detected in $basename.")
        [Console]::Error.WriteLine('Remove secrets and use environment variables or a secrets manager:')
        
        $displayCount = [Math]::Min(10, $findings.Count)
        for ($i = 0; $i -lt $displayCount; $i++) {
            [Console]::Error.WriteLine($findings[$i])
        }
        
        if ($findings.Count -gt 10) {
            [Console]::Error.WriteLine("  ... and $($findings.Count - 10) more")
        }
        
        $blocked = $true
    }
}

if ($blocked) {
    exit 2
} else {
    exit 0
}
