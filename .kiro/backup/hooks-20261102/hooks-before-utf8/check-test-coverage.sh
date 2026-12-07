#!/usr/bin/env bash
# Hook: Enforce test coverage threshold before writing production code files.
# Trigger: preToolUse on fs_write
# Exit 0 = allow, Exit 2 = block (returns STDERR to LLM)

set -euo pipefail

# Production code file extensions (languages that need test coverage)
PROD_EXTENSIONS=(.py .ts .js .tsx .jsx .go .rs)

# Test file patterns to exclude
TEST_PATTERNS=(
    '*/tests/*' '*/test/*' '*/__tests__/*'
    '*_test.go' '*.test.ts' '*.test.js' '*.test.tsx' '*.test.jsx'
    'test_*.py' '*_test.py'
)

function is_production_code() {
    local path="$1"
    
    # Check if file has production code extension
    local ext="${path##*.}"
    ext=".$ext"
    
    local has_prod_ext=false
    for prod_ext in "${PROD_EXTENSIONS[@]}"; do
        if [[ "$ext" == "$prod_ext" ]]; then
            has_prod_ext=true
            break
        fi
    done
    
    if [[ "$has_prod_ext" == "false" ]]; then
        return 1
    fi
    
    # Check if path matches any test pattern
    for pattern in "${TEST_PATTERNS[@]}"; do
        # Convert glob pattern to match
        if [[ "$path" == $pattern ]]; then
            return 1
        fi
    done
    
    return 0
}

function find_project_root() {
    local start_path="$1"
    local dir
    dir="$(dirname "$start_path")"
    
    local indicators=(requirements.txt pyproject.toml package.json go.mod Cargo.toml)
    
    # Walk up directory tree looking for project indicators
    while [[ "$dir" != "/" ]]; do
        for indicator in "${indicators[@]}"; do
            if [[ -f "$dir/$indicator" ]]; then
                echo "$dir"
                return
            fi
        done
        dir="$(dirname "$dir")"
    done
    
    # Fallback: current working directory
    pwd
}

function get_coverage_threshold() {
    local threshold_file=".kiro/settings/test-coverage-threshold.txt"
    
    if [[ -f "$threshold_file" ]]; then
        local content
        content=$(cat "$threshold_file" | tr -d '[:space:]')
        if [[ "$content" =~ ^[0-9]+$ ]] && [[ $content -ge 0 ]] && [[ $content -le 100 ]]; then
            echo "$content"
            return
        fi
    fi
    
    echo "80"  # Default threshold
}

# Read event from stdin
EVENT=$(cat)

# Parse JSON using jq (fallback to python if jq not available)
if command -v jq &> /dev/null; then
    TOOL_INPUT=$(echo "$EVENT" | jq -r '.tool_input // {}')
    OPS=$(echo "$TOOL_INPUT" | jq -c '.ops // [.]')
else
    # Fallback: use python for JSON parsing
    TOOL_INPUT=$(echo "$EVENT" | python3 -c "import sys, json; event = json.load(sys.stdin); print(json.dumps(event.get('tool_input', {})))")
    OPS=$(echo "$TOOL_INPUT" | python3 -c "import sys, json; inp = json.load(sys.stdin); print(json.dumps(inp.get('ops', [inp])))")
fi

# Extract production files being written
PROD_FILES=()
if command -v jq &> /dev/null; then
    OP_COUNT=$(echo "$OPS" | jq 'length')
    for ((i=0; i<$OP_COUNT; i++)); do
        OP=$(echo "$OPS" | jq -c ".[$i]")
        OP_TYPE=$(echo "$OP" | jq -r '.type // "write"')
        
        # Only check write/create operations
        if [[ "$OP_TYPE" != "write" ]] && [[ "$OP_TYPE" != "create" ]]; then
            continue
        fi
        
        PATH=$(echo "$OP" | jq -r '.path // ""')
        if [[ -n "$PATH" ]] && is_production_code "$PATH"; then
            PROD_FILES+=("$PATH")
        fi
    done
else
    # Fallback: python parsing
    PROD_FILES_JSON=$(echo "$OPS" | python3 -c "
import sys, json
ops = json.load(sys.stdin)
prod_files = []
for op in ops:
    op_type = op.get('type', 'write')
    if op_type not in ('write', 'create'):
        continue
    path = op.get('path', '')
    if path:
        prod_files.append(path)
print(json.dumps(prod_files))
")
    mapfile -t PROD_FILES < <(echo "$PROD_FILES_JSON" | python3 -c "import sys, json; print('\n'.join(json.load(sys.stdin)))")
fi

# If no production code files are being written, allow
if [[ ${#PROD_FILES[@]} -eq 0 ]]; then
    exit 0
fi

# Check for override flag (emergency use only)
SKIP_CHECK=false
if command -v jq &> /dev/null; then
    SKIP_CHECK=$(echo "$TOOL_INPUT" | jq -r '.skip_coverage_check // false')
else
    SKIP_CHECK=$(echo "$TOOL_INPUT" | python3 -c "import sys, json; print(json.load(sys.stdin).get('skip_coverage_check', False))" | tr '[:upper:]' '[:lower:]')
fi

if [[ "$SKIP_CHECK" == "true" ]]; then
    TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')
    LOG_DIR=".kiro/logs"
    LOG_FILE="$LOG_DIR/coverage-check-overrides.log"
    
    # Ensure log directory exists
    mkdir -p "$LOG_DIR"
    
    # Log override usage
    echo "$TIMESTAMP - Coverage check skipped for: ${PROD_FILES[*]}" >> "$LOG_FILE"
    
    echo "⚠️  WARNING: Test coverage check SKIPPED (override flag used)" >&2
    echo "   Logged to: $LOG_FILE" >&2
    exit 0
fi

# Find project root from first production file
PROJECT_ROOT=$(find_project_root "${PROD_FILES[0]}")
THRESHOLD=$(get_coverage_threshold)

# Change to project root to run tests
ORIGINAL_DIR=$(pwd)
cd "$PROJECT_ROOT"

# Check if test runner script exists
TEST_RUNNER_SCRIPT="$PROJECT_ROOT/.kiro/scripts/run-tests-with-coverage.sh"
if [[ ! -f "$TEST_RUNNER_SCRIPT" ]]; then
    # Fallback to global .kiro path (for multi-project setups)
    TEST_RUNNER_SCRIPT=".kiro/scripts/run-tests-with-coverage.sh"
    if [[ ! -f "$TEST_RUNNER_SCRIPT" ]]; then
        echo "⚠️  WARNING: Test runner script not found, skipping coverage check" >&2
        echo "   Expected: .kiro/scripts/run-tests-with-coverage.sh" >&2
        cd "$ORIGINAL_DIR"
        exit 0
    fi
fi

# Run test runner with coverage
TEST_OUTPUT=$(bash "$TEST_RUNNER_SCRIPT" --threshold "$THRESHOLD" 2>&1) || TEST_EXIT_CODE=$?

cd "$ORIGINAL_DIR"

if [[ ${TEST_EXIT_CODE:-0} -eq 0 ]]; then
    # Tests passed and coverage met threshold
    exit 0
elif [[ ${TEST_EXIT_CODE:-0} -eq 2 ]]; then
    # Unable to run tests (missing tools, project type detection failed)
    echo "⚠️  WARNING: Unable to run test coverage check" >&2
    echo "$TEST_OUTPUT" >&2
    echo "" >&2
    echo "Skipping coverage enforcement (test runner failure)" >&2
    exit 0
else
    # Tests failed or coverage below threshold - BLOCK
    echo "❌ Test coverage check FAILED" >&2
    echo "" >&2
    echo "$TEST_OUTPUT" >&2
    echo "" >&2
    echo "Production code files being modified:" >&2
    for file in "${PROD_FILES[@]}"; do
        echo "  - $file" >&2
    done
    echo "" >&2
    echo "To override (emergency use only): add skip_coverage_check: true to tool input" >&2
    exit 2
fi
