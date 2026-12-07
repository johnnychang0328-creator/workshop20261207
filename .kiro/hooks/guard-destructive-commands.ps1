# Hook: Block dangerous shell commands that could cause irreversible damage.
# Trigger: preToolUse on execute_bash
# Exit 0 = allow, Exit 2 = block (returns STDERR to LLM)

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'

$EVENT = [Console]::In.ReadToEnd()

try {
    $event = $EVENT | ConvertFrom-Json
} catch {
    [Console]::Error.WriteLine("Hook error: failed to parse event: $_")
    exit 1
}

$RULES = @(
    @{
        desc = 'Recursive delete of root/home'
        block = 'rm\s+.*-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(/\s|/\s*$|~\s|~\s*$|\$HOME\s|\$HOME\s*$)'
        allow = $null
    },
    @{
        desc = 'SQL destructive operation'
        block = '\b(DROP\s+(TABLE|DATABASE)|TRUNCATE\s+TABLE)\b'
        allow = $null
    },
    @{
        desc = 'Terraform destroy without target'
        block = 'terraform\s+destroy\b'
        allow = 'terraform\s+destroy\s+.*-target\b'
    },
    @{
        desc = 'Docker system prune'
        block = 'docker\s+system\s+prune\b'
        allow = $null
    },
    @{
        desc = 'Disk format or raw write'
        block = '\b(mkfs\b|dd\s+if=.*/dev/)'
        allow = $null
    },
    @{
        desc = 'Force push to protected branch'
        block = 'git\s+push\s+.*--force.*\b(main|master|production)\b'
        allow = $null
    },
    @{
        desc = 'Delete critical Kubernetes namespace'
        block = 'kubectl\s+delete\s+namespace\s+(kube-system|production|default)\b'
        allow = $null
    }
)

$inp = $event.tool_input
if (-not $inp) { $inp = @{} }

$command = $inp.command
if (-not $command) { exit 0 }

foreach ($rule in $RULES) {
    if ($command -match $rule.block) {
        if ($rule.allow -and ($command -match $rule.allow)) {
            continue
        }
        
        [Console]::Error.WriteLine("BLOCKED: $($rule.desc)")
        $cmdPreview = $command
        if ($cmdPreview.Length -gt 200) {
            $cmdPreview = $cmdPreview.Substring(0, 200)
        }
        [Console]::Error.WriteLine("Command: $cmdPreview")
        [Console]::Error.WriteLine('This command could cause irreversible damage. Ask the user for explicit approval.')
        exit 2
    }
}

exit 0
