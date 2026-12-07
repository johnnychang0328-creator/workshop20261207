#!/usr/bin/env bash
# guard-code-writes.sh
# Blocks architect from writing production code directly
# Usage: Called by preToolUse hook when fs_write is invoked

set -euo pipefail

TOOL_NAME="${1:-}"
TOOL_PARAMS="${2:-}"

# Parse file path from tool parameters
FILE_PATH=$(echo "$TOOL_PARAMS" | jq -r '.path // empty' 2>/dev/null || echo "")

if [ -z "$FILE_PATH" ]; then
  exit 0  # No path to check
fi

# Define file patterns that require subagent delegation
PRODUCTION_CODE_PATTERNS=(
  "\.dart$"
  "\.ts$"
  "\.tsx$"
  "\.js$"
  "\.jsx$"
  "\.py$"
  "\.go$"
  "\.rs$"
  "\.java$"
  "\.kt$"
  "\.c$"
  "\.cpp$"
  "\.h$"
  "\.hpp$"
  "\.rb$"
  "\.php$"
  "\.sh$"
  "\.bash$"
)

TEST_PATTERNS=(
  "_test\.dart$"
  "\.test\.ts$"
  "\.test\.js$"
  "test_.*\.py$"
  "_test\.go$"
  "_test\.rs$"
  "^test/"
  "^tests/"
  "^__tests__/"
)

IAC_PATTERNS=(
  "\.tf$"
  "\.tfvars$"
  "_stack\.py$"
  "cdk\.json$"
  "Dockerfile"
  "docker-compose\.yml$"
  "\.github/workflows/.*\.yml$"
)

CONFIG_PATTERNS=(
  "package\.json$"
  "package-lock\.json$"
  "pubspec\.yaml$"
  "pubspec\.lock$"
  "Cargo\.toml$"
  "Cargo\.lock$"
  "go\.mod$"
  "go\.sum$"
  "pom\.xml$"
  "build\.gradle$"
  "requirements\.txt$"
  "pyproject\.toml$"
  "\.env"
)

AGENT_SYSTEM_PATTERNS=(
  "\.kiro/agents/.*\.json$"
  "\.kiro/agents/.*\.md$"
  "\.kiro/hooks/.*\.sh$"
  "\.kiro/hooks/.*\.ps1$"
  "\.kiro/skills/.*/SKILL\.md$"
  "\.kiro/steering/.*\.md$"
)

# Define allowed patterns (architect can write these)
ALLOWED_PATTERNS=(
  "\.kiro/specs/.*/spec\.md$"
  "\.kiro/specs/.*/tasks\.md$"
  "\.kiro/specs/.*/decisions\.md$"
  "\.kiro/specs/.*/prd/.*\.md$"
  "\.kiro/specs/currentspec\.md$"
  "issues/.*/report\.md$"
  "issues/.*/summary\.md$"
  "docs/tech\.md$"
  "docs/fixes/.*\.md$"
  "docs/.*\.md$"  # Allow other doc writes
)

# Check if file is in allowed list
for pattern in "${ALLOWED_PATTERNS[@]}"; do
  if echo "$FILE_PATH" | grep -qE "$pattern"; then
    exit 0  # Allowed
  fi
done

# Check if file matches forbidden patterns
is_forbidden=false
forbidden_type=""

for pattern in "${PRODUCTION_CODE_PATTERNS[@]}"; do
  if echo "$FILE_PATH" | grep -qE "$pattern"; then
    is_forbidden=true
    forbidden_type="production code"
    break
  fi
done

if [ "$is_forbidden" = false ]; then
  for pattern in "${TEST_PATTERNS[@]}"; do
    if echo "$FILE_PATH" | grep -qE "$pattern"; then
      is_forbidden=true
      forbidden_type="test code"
      break
    fi
  done
fi

if [ "$is_forbidden" = false ]; then
  for pattern in "${IAC_PATTERNS[@]}"; do
    if echo "$FILE_PATH" | grep -qE "$pattern"; then
      is_forbidden=true
      forbidden_type="infrastructure code"
      break
    fi
  done
fi

if [ "$is_forbidden" = false ]; then
  for pattern in "${CONFIG_PATTERNS[@]}"; do
    if echo "$FILE_PATH" | grep -qE "$pattern"; then
      is_forbidden=true
      forbidden_type="configuration file"
      break
    fi
  done
fi

if [ "$is_forbidden" = false ]; then
  for pattern in "${AGENT_SYSTEM_PATTERNS[@]}"; do
    if echo "$FILE_PATH" | grep -qE "$pattern"; then
      is_forbidden=true
      forbidden_type="agent system file"
      break
    fi
  done
fi

# Block if forbidden
if [ "$is_forbidden" = true ]; then
  cat >&2 <<EOF
❌ ORCHESTRATION VIOLATION

File: $FILE_PATH
Type: $forbidden_type

The architect agent is NOT allowed to write $forbidden_type directly.

REQUIRED ACTION:
Delegate this work to the appropriate subagent:

- Production code → coder agent
- Test code → coder agent
- Infrastructure → ops agent
- Agent system → maintenance agent
- Configuration → coder or ops agent

Use the 'subagent' tool to spawn the appropriate agent.

See: .kiro/steering/orchestration-rules.md for full rules.
EOF
  exit 1
fi

# File is not explicitly forbidden or allowed - allow with caution
exit 0
