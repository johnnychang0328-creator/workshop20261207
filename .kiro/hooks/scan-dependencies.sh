#!/usr/bin/env bash

# Hook to scan dependencies for vulnerabilities before file write.
#
# Intercepts writes to dependency files (requirements.txt, package.json, etc.)
# and triggers vulnerability scanning using the scan-for-vulnerabilities script.
# Blocks writes if critical vulnerabilities (CVSS >= 9.0) are found.
#
# Trigger: preToolUse on fs_write
# Exit codes:
#   0: Allow write (no critical vulnerabilities)
#   2: Block write (critical vulnerabilities found)
#
# Override flag: --skip-security-scan (logs warning, allows write)

set -euo pipefail

# ANSI colors for output
RED='\033[31m'
GREEN='\033[32m'
YELLOW='\033[33m'
BLUE='\033[34m'
RESET='\033[0m'

log() {
    echo -e "[${BLUE} INFO ${RESET}] $*"
}

success() {
    echo -e "[${GREEN} OK ${RESET}] $*"
}

warn() {
    echo -e "[${YELLOW} WARN ${RESET}] $*"
}

err() {
    echo -e "[${RED} ERROR ${RESET}] $*" >&2
}

# Read event from stdin
EVENT=$(cat)

# Parse JSON event (prefers jq, falls back to Python)
USE_JQ=false
USE_PYTHON=false

if command -v jq &> /dev/null; then
    USE_JQ=true
elif command -v python3 &> /dev/null; then
    USE_PYTHON=true
else
    err "Neither jq nor python3 is available for JSON parsing."
    err "Install jq or python3 to use this hook."
    exit 1
fi

# Helper function: extract JSON value with fallback
json_extract() {
    local json_input="$1"
    local jq_filter="$2"
    
    if [ "$USE_JQ" = true ]; then
        echo "$json_input" | jq -r "$jq_filter"
    else
        # Python fallback - convert jq filter to Python
        # This handles the common patterns used in this script
        echo "$json_input" | python3 -c "
import sys, json
data = json.load(sys.stdin)
try:
    filter_str = '''$jq_filter'''
    if '.tool_input.operations' in filter_str:
        # Handle operations array access
        if 'length' in filter_str:
            ops = data.get('tool_input', {}).get('operations', [data.get('tool_input', {})])
            print(len(ops) if isinstance(ops, list) else 1)
        elif '[' in filter_str and '].path' in filter_str:
            # Extract specific operation path
            import re
            idx_match = re.search(r'\[(\d+)\]', filter_str)
            if idx_match:
                idx = int(idx_match.group(1))
                ops = data.get('tool_input', {}).get('operations', [data.get('tool_input', {})])
                if idx < len(ops):
                    print(ops[idx].get('path', ''))
    elif '.tool_input.args' in filter_str:
        # Handle args array check
        args = data.get('tool_input', {}).get('args', [])
        if '--skip-security-scan' in args:
            sys.exit(0)
        else:
            sys.exit(1)
except Exception:
    print('')
" 2>/dev/null || echo ""
    fi
}

# Helper function: check if JSON contains value (for existence checks)
json_exists() {
    local json_input="$1"
    local jq_filter="$2"
    
    if [ "$USE_JQ" = true ]; then
        echo "$json_input" | jq -e "$jq_filter" &> /dev/null
        return $?
    else
        # Python fallback for existence check
        local result
        result=$(echo "$json_input" | python3 -c "
import sys, json
data = json.load(sys.stdin)
try:
    args = data.get('tool_input', {}).get('args', [])
    if '--skip-security-scan' in args:
        sys.exit(0)
    else:
        sys.exit(1)
except Exception:
    sys.exit(1)
" 2>/dev/null)
        return $?
    fi
}

# Dependency files that trigger scanning
DEPENDENCY_FILES=(
    "requirements.txt"
    "pyproject.toml"
    "package.json"
    "package-lock.json"
    "Cargo.toml"
    "Cargo.lock"
    "go.mod"
    "go.sum"
    "pom.xml"
    "build.gradle"
    "Gemfile"
    "Gemfile.lock"
)

# Check for override flag
SKIP_SCAN=false
if json_exists "$EVENT" '.tool_input.args[]? | select(. == "--skip-security-scan")'; then
    SKIP_SCAN=true
fi

if [ "$SKIP_SCAN" = true ]; then
    warn "Security scan SKIPPED via --skip-security-scan flag"
    warn "This override has been logged to .kiro/logs/dependency-scans.log"
    
    # Log the override
    LOG_DIR=".kiro/logs"
    mkdir -p "$LOG_DIR"
    TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')
    echo "$TIMESTAMP - OVERRIDE - Security scan skipped by user" >> "$LOG_DIR/dependency-scans.log"
    
    exit 0
fi

# Parse operations from event
OPS_COUNT=$(json_extract "$EVENT" '.tool_input.operations // [.tool_input] | length')

BLOCKED=false
SCANNED_FILES=()

for ((i=0; i<OPS_COUNT; i++)); do
    PATH_FIELD=$(json_extract "$EVENT" ".tool_input.operations[$i].path // .tool_input.path // empty")
    
    if [ -z "$PATH_FIELD" ]; then
        continue
    fi
    
    FILE_NAME=$(basename "$PATH_FIELD")
    
    # Check if this is a dependency file
    IS_DEP_FILE=false
    for dep_file in "${DEPENDENCY_FILES[@]}"; do
        if [ "$FILE_NAME" = "$dep_file" ]; then
            IS_DEP_FILE=true
            break
        fi
    done
    
    if [ "$IS_DEP_FILE" = false ]; then
        continue
    fi
    
    log "Detected dependency file write: $FILE_NAME"
    
    # Determine full path
    FULL_PATH="$PATH_FIELD"
    if [[ ! "$PATH_FIELD" = /* ]]; then
        FULL_PATH="$(pwd)/$PATH_FIELD"
    fi
    
    # Check if file exists (for updates) or will exist (for new files)
    if [ ! -f "$FULL_PATH" ]; then
        warn "Cannot scan $FILE_NAME - file does not exist yet. Will be scanned on next write."
        continue
    fi
    
    # Path to scan script
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    SCAN_SCRIPT="$SCRIPT_DIR/../scripts/scan-for-vulnerabilities.sh"
    
    if [ ! -f "$SCAN_SCRIPT" ]; then
        warn "Scan script not found at $SCAN_SCRIPT - skipping security scan"
        continue
    fi
    
    log "Running vulnerability scan on $FILE_NAME..."
    
    # Run the scan script
    set +e
    OUTPUT=$("$SCAN_SCRIPT" "$FULL_PATH" 2>&1)
    EXIT_CODE=$?
    set -e
    
    # Display scan output
    echo "$OUTPUT"
    
    if [ $EXIT_CODE -eq 1 ]; then
        # Critical vulnerabilities found
        err ""
        err "🔒 BLOCKED: Critical vulnerabilities detected in $FILE_NAME"
        err "   Fix the vulnerabilities before proceeding."
        err ""
        err "To override (NOT RECOMMENDED): use --skip-security-scan flag"
        BLOCKED=true
    elif [ $EXIT_CODE -eq 0 ]; then
        success "No critical vulnerabilities found in $FILE_NAME"
    else
        warn "Scan script returned unexpected exit code: $EXIT_CODE"
    fi
    
    SCANNED_FILES+=("$FILE_NAME")
done

# Log the scan
if [ ${#SCANNED_FILES[@]} -gt 0 ]; then
    LOG_DIR=".kiro/logs"
    mkdir -p "$LOG_DIR"
    TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')
    FILE_LIST=$(IFS=', '; echo "${SCANNED_FILES[*]}")
    STATUS="ALLOWED"
    if [ "$BLOCKED" = true ]; then
        STATUS="BLOCKED"
    fi
    echo "$TIMESTAMP - $STATUS - Scanned: $FILE_LIST" >> "$LOG_DIR/dependency-scans.log"
fi

if [ "$BLOCKED" = true ]; then
    exit 2
else
    exit 0
fi
