#!/usr/bin/env bash
# Run tests with coverage and validate against threshold
# Auto-detects project type and uses appropriate test runner

set -euo pipefail

# Default threshold
THRESHOLD=80

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

function log_success { echo -e "${GREEN}✓ $1${NC}"; }
function log_error { echo -e "${RED}✗ $1${NC}"; }
function log_info { echo -e "${CYAN}ℹ $1${NC}"; }

function show_help {
    cat <<EOF
Usage: run-tests-with-coverage.sh [--threshold <number>] [--help]

Runs project tests with coverage analysis and validates against threshold.

Options:
  --threshold <number>  Minimum coverage percentage required (default: 80)
  --help                Show this help message

Auto-detects project type:
  - Python: pytest --cov (requires pytest-cov)
  - TypeScript/JavaScript: jest --coverage
  - Go: go test -cover ./...
  - Rust: cargo tarpaulin

Exit codes:
  0 - Tests pass and coverage meets threshold
  1 - Tests fail or coverage below threshold
  2 - Unable to detect project type or run tests
EOF
    exit 0
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --threshold)
            THRESHOLD="$2"
            shift 2
            ;;
        --help)
            show_help
            ;;
        *)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 2
            ;;
    esac
done

# Detect project type
function detect_project_type {
    if [[ -f "requirements.txt" ]] || [[ -f "pyproject.toml" ]]; then
        echo "python"
    elif [[ -f "package.json" ]]; then
        echo "javascript"
    elif [[ -f "go.mod" ]]; then
        echo "go"
    elif [[ -f "Cargo.toml" ]]; then
        echo "rust"
    else
        echo ""
    fi
}

# Extract coverage percentage from output
function extract_coverage {
    local output="$1"
    local project_type="$2"
    local coverage=""
    
    case "$project_type" in
        python)
            # pytest-cov: "TOTAL ... 94%"
            coverage=$(echo "$output" | grep -oP 'TOTAL\s+\d+\s+\d+\s+\K\d+(?=%)' | tail -1)
            ;;
        javascript)
            # Jest: "All files | 94.11"
            coverage=$(echo "$output" | grep "All files" | grep -oP '\|\s+[\d.]+\s+\|\s+[\d.]+\s+\|\s+[\d.]+\s+\|\s+\K[\d.]+' | head -1)
            if [[ -n "$coverage" ]]; then
                # Round to integer
                coverage=$(printf "%.0f" "$coverage")
            fi
            ;;
        go)
            # go test: "coverage: 91.4% of statements"
            coverage=$(echo "$output" | grep -oP 'coverage:\s+\K[\d.]+(?=%)' | tail -1)
            if [[ -n "$coverage" ]]; then
                coverage=$(printf "%.0f" "$coverage")
            fi
            ;;
        rust)
            # cargo-tarpaulin: "90.00% coverage"
            coverage=$(echo "$output" | grep -oP '\K[\d.]+(?=% coverage)' | tail -1)
            if [[ -n "$coverage" ]]; then
                coverage=$(printf "%.0f" "$coverage")
            fi
            ;;
    esac
    
    echo "$coverage"
}

# Main execution
PROJECT_TYPE=$(detect_project_type)

if [[ -z "$PROJECT_TYPE" ]]; then
    log_error "Unable to detect project type"
    log_info "Supported: Python (requirements.txt/pyproject.toml), JavaScript (package.json), Go (go.mod), Rust (Cargo.toml)"
    exit 2
fi

log_info "Detected project type: $PROJECT_TYPE"
log_info "Coverage threshold: $THRESHOLD%"

# Run tests with coverage
TEST_OUTPUT=""
EXIT_CODE=0

case "$PROJECT_TYPE" in
    python)
        log_info "Running: pytest --cov --cov-report=term-missing"
        TEST_OUTPUT=$(pytest --cov --cov-report=term-missing 2>&1) || EXIT_CODE=$?
        ;;
    javascript)
        log_info "Running: npm test -- --coverage --coverage-reporters=text"
        TEST_OUTPUT=$(npm test -- --coverage --coverage-reporters=text 2>&1) || EXIT_CODE=$?
        ;;
    go)
        log_info "Running: go test -cover ./..."
        TEST_OUTPUT=$(go test -cover ./... 2>&1) || EXIT_CODE=$?
        ;;
    rust)
        log_info "Running: cargo tarpaulin"
        # Check if cargo-tarpaulin is installed
        if ! command -v cargo-tarpaulin &> /dev/null; then
            log_error "cargo-tarpaulin not installed. Install with: cargo install cargo-tarpaulin"
            exit 2
        fi
        TEST_OUTPUT=$(cargo tarpaulin 2>&1) || EXIT_CODE=$?
        ;;
esac

# Display test output
echo ""
echo "--- Test Output ---"
echo "$TEST_OUTPUT"
echo "--- End Test Output ---"
echo ""

# Check if tests passed
if [[ $EXIT_CODE -ne 0 ]]; then
    log_error "Tests failed with exit code $EXIT_CODE"
    exit 1
fi

# Extract coverage
COVERAGE=$(extract_coverage "$TEST_OUTPUT" "$PROJECT_TYPE")

if [[ -z "$COVERAGE" ]]; then
    log_error "Unable to extract coverage percentage from test output"
    log_info "This might indicate a test runner configuration issue or missing coverage tool"
    exit 2
fi

# Display and validate coverage
echo ""
log_info "Coverage: $COVERAGE%"

if [[ $COVERAGE -ge $THRESHOLD ]]; then
    log_success "Coverage meets threshold ($COVERAGE% >= $THRESHOLD%)"
    exit 0
else
    log_error "Coverage below threshold ($COVERAGE% < $THRESHOLD%)"
    exit 1
fi
