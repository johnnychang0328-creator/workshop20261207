# Kiro Hooks

This directory contains hooks for the Kiro agent system. Hooks provide safety guardrails, context injection, and workflow tracking.

## PowerShell Versions (Windows)

All hooks have been converted to PowerShell (`.ps1`) for native Windows support without Git Bash popup windows.

### Available Hooks

1. **check-dependency-pins.ps1** - Validates dependency versions are pinned (no ^, ~, *, >= ranges)
2. **check-secrets.ps1** - Prevents accidental commits of API keys, tokens, and private keys
3. **guard-destructive-commands.ps1** - Blocks dangerous commands (rm -rf /, DROP TABLE, etc.)
4. **validate-environment.ps1** - Checks required tools (python, git, node, etc.) are installed
5. **git-context.ps1** - Injects git status into agent context
6. **config-drift-guard.ps1** - Prevents unauthorized changes to Kiro configuration files
7. **flywheel-log.ps1** - Logs assistant responses for flywheel analysis
8. **flywheel-correction.ps1** - Detects and logs user corrections for continuous improvement
9. **guard-browser-launch.ps1** - Blocks launching the installed Chrome or Edge (antivirus risk) from shell commands and code writes. Rule: `.kiro/steering/browser-usage.md`. Self-test: `guard-browser-launch.tests.ps1`. Agents without this hook in their config are covered only by their prompt and the steering rule

## Disabled Shell Scripts

The original `.sh.disabled` files are kept as reference. They are not executed by Kiro.

## Re-enabling Shell Scripts (Not Recommended on Windows)

If you want to re-enable the Bash versions (will cause popup windows):

```bash
cd .kiro/hooks
ren *.sh.disabled *.sh
```

To disable them again:

```bash
cd .kiro/hooks
ren *.sh *.sh.disabled
```

## Hook Triggers

- **preToolUse** - Before file writes or command execution
- **userPromptSubmit** - When user sends a message
- **agentSpawn** - When a new agent is spawned
- **stop** - After each assistant response

## Bypassing Hooks

Some hooks respect environment variables:

- `KIRO_ALLOW_CONFIG_WRITES=1` - Allows writing to `.kiro/` config directories

## Notes

- PowerShell hooks run silently without popup windows
- All hooks maintain the same functionality as their Bash counterparts
- Hooks are essential for safe multi-agent operation
