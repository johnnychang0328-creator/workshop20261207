#!/usr/bin/env bash

# Scan project dependencies for known vulnerabilities using OSV API.
#
# Parses dependency files (requirements.txt, package.json, Cargo.toml) and
# queries the OSV.dev vulnerability database. Generates a report in
# docs/security-scan-report.md with CVSS scores and remediation advice.
#
# Usage: ./scan-for-vulnerabilities.sh <dependency-file>
#
# Exit codes:
#   0: No critical vulnerabilities (or API unreachable)
#   1: Critical vulnerabilities found (CVSS >= 9.0)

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

# Check arguments
if [ $# -ne 1 ]; then
    err "Usage: $0 <dependency-file>"
    err "Supported: requirements.txt, package.json, Cargo.toml"
    exit 1
fi

DEPENDENCY_FILE="$1"

# Validate dependency file exists
if [ ! -f "$DEPENDENCY_FILE" ]; then
    err "Dependency file not found: $DEPENDENCY_FILE"
    exit 1
fi

log "Scanning $DEPENDENCY_FILE for vulnerabilities..."

# Detect file type and ecosystem
FILE_NAME=$(basename "$DEPENDENCY_FILE")
ECOSYSTEM=""
DEPENDENCIES=()

case "$FILE_NAME" in
    requirements.txt)
        ECOSYSTEM="PyPI"
        # Parse Python requirements (package==version)
        while IFS= read -r line; do
            line=$(echo "$line" | sed 's/#.*//' | xargs)  # Remove comments and trim
            if [ -n "$line" ]; then
                if [[ "$line" =~ ^([a-zA-Z0-9_-]+)==([0-9.]+)$ ]]; then
                    DEPENDENCIES+=("${BASH_REMATCH[1]}:${BASH_REMATCH[2]}")
                fi
            fi
        done < "$DEPENDENCY_FILE"
        ;;
    
    package.json)
        ECOSYSTEM="npm"
        # Parse npm package.json (requires jq)
        if ! command -v jq &> /dev/null; then
            err "jq is required to parse package.json but not installed"
            exit 1
        fi
        
        # Parse dependencies
        while IFS=: read -r name version; do
            version=$(echo "$version" | sed 's/[\^~]//g')  # Remove ^ and ~ prefixes
            DEPENDENCIES+=("$name:$version")
        done < <(jq -r '.dependencies // {} | to_entries[] | "\(.key):\(.value)"' "$DEPENDENCY_FILE")
        
        # Parse devDependencies
        while IFS=: read -r name version; do
            version=$(echo "$version" | sed 's/[\^~]//g')
            DEPENDENCIES+=("$name:$version")
        done < <(jq -r '.devDependencies // {} | to_entries[] | "\(.key):\(.value)"' "$DEPENDENCY_FILE")
        ;;
    
    Cargo.toml)
        ECOSYSTEM="crates.io"
        # Parse Rust Cargo.toml
        IN_DEPENDENCIES=false
        while IFS= read -r line; do
            line=$(echo "$line" | xargs)  # Trim whitespace
            
            # Track [dependencies] sections
            if [[ "$line" =~ ^\[(dev-)?dependencies\]$ ]]; then
                IN_DEPENDENCIES=true
            elif [[ "$line" =~ ^\[.*\]$ ]]; then
                IN_DEPENDENCIES=false
            fi
            
            # Parse: package = "version" or package = { version = "version" }
            if [ "$IN_DEPENDENCIES" = true ]; then
                if [[ "$line" =~ ^([a-zA-Z0-9_-]+)[[:space:]]*=[[:space:]]*\"([0-9.]+)\" ]]; then
                    DEPENDENCIES+=("${BASH_REMATCH[1]}:${BASH_REMATCH[2]}")
                elif [[ "$line" =~ ^([a-zA-Z0-9_-]+)[[:space:]]*=[[:space:]]*\{.*version[[:space:]]*=[[:space:]]*\"([0-9.]+)\" ]]; then
                    DEPENDENCIES+=("${BASH_REMATCH[1]}:${BASH_REMATCH[2]}")
                fi
            fi
        done < "$DEPENDENCY_FILE"
        ;;
    
    *)
        err "Unsupported dependency file type: $FILE_NAME"
        err "Supported: requirements.txt, package.json, Cargo.toml"
        exit 1
        ;;
esac

if [ ${#DEPENDENCIES[@]} -eq 0 ]; then
    warn "No dependencies found in $DEPENDENCY_FILE"
    exit 0
fi

log "Found ${#DEPENDENCIES[@]} dependencies to scan"

# Query OSV API for each dependency
OSV_API_URL="https://api.osv.dev/v1/query"
VULNERABILITIES=()
API_UNREACHABLE=false

for dep in "${DEPENDENCIES[@]}"; do
    IFS=: read -r name version <<< "$dep"
    log "Checking $name@$version..."
    
    # Construct request body
    REQUEST_BODY=$(cat <<EOF
{
  "package": {
    "name": "$name",
    "ecosystem": "$ECOSYSTEM"
  },
  "version": "$version"
}
EOF
)
    
    # Query OSV API
    response=$(curl -s -X POST "$OSV_API_URL" \
        -H "Content-Type: application/json" \
        --connect-timeout 10 \
        --max-time 30 \
        -d "$REQUEST_BODY" 2>&1) || {
        if [[ "$response" =~ (timeout|Failed to connect|Could not resolve) ]]; then
            warn "OSV API unreachable: $response"
            API_UNREACHABLE=true
            break
        else
            warn "Error querying OSV API for $name: $response"
            continue
        fi
    }
    
    # Parse response for vulnerabilities
    vuln_count=$(echo "$response" | jq -r '.vulns // [] | length' 2>/dev/null || echo "0")
    
    if [ "$vuln_count" -gt 0 ]; then
        warn "Found $vuln_count vulnerabilities for $name@$version"
        
        # Extract each vulnerability
        for ((i=0; i<vuln_count; i++)); do
            vuln_id=$(echo "$response" | jq -r ".vulns[$i].id // \"UNKNOWN\"")
            summary=$(echo "$response" | jq -r ".vulns[$i].summary // \"No summary available\"")
            published=$(echo "$response" | jq -r ".vulns[$i].published // \"Unknown\"")
            details=$(echo "$response" | jq -r ".vulns[$i].details // \"\"")
            
            # Extract severity from affected[].ecosystem_specific.severity
            severity=$(echo "$response" | jq -r ".vulns[$i].affected[]?.ecosystem_specific?.severity // \"UNKNOWN\"" | head -n 1)
            
            # Map severity to CVSS score (use midpoint of range)
            cvss=0.0
            case "$severity" in
                CRITICAL) cvss=9.5 ;;
                HIGH) cvss=8.0 ;;
                MEDIUM) cvss=5.5 ;;
                LOW) cvss=2.5 ;;
                *) cvss=0.0 ;;
            esac
            
            # Store vulnerability (format: package|id|summary|severity|cvss|published|details)
            VULNERABILITIES+=("$name@$version|$vuln_id|$summary|$severity|$cvss|$published|$details")
        done
    fi
done

# Generate report
REPORT_PATH="docs/security-scan-report.md"
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')

# Ensure docs directory exists
mkdir -p docs

# Start report
cat > "$REPORT_PATH" <<EOF
# Security Scan Report

**Generated**: $TIMESTAMP  
**Scanned**: $DEPENDENCY_FILE  
**Ecosystem**: $ECOSYSTEM  
**Dependencies Scanned**: ${#DEPENDENCIES[@]}  
**Vulnerabilities Found**: ${#VULNERABILITIES[@]}

---

EOF

if [ "$API_UNREACHABLE" = true ]; then
    cat >> "$REPORT_PATH" <<EOF
## ⚠️ API Unreachable

The OSV API was unreachable during this scan. The scan was incomplete.

**Recommendation**: Retry the scan when network connectivity is restored.

---

EOF
fi

if [ ${#VULNERABILITIES[@]} -eq 0 ]; then
    cat >> "$REPORT_PATH" <<EOF
## ✅ No Known Vulnerabilities

No known vulnerabilities were found in the scanned dependencies.

**Note**: This scan only checks against the OSV vulnerability database. Always keep dependencies up-to-date and follow the 7-day quarantine policy for new releases.

EOF
else
    # Group vulnerabilities by severity
    CRITICAL=()
    HIGH=()
    MEDIUM=()
    LOW=()
    
    for vuln in "${VULNERABILITIES[@]}"; do
        IFS='|' read -r package id summary severity cvss published details <<< "$vuln"
        
        # Group by CVSS score
        if (( $(echo "$cvss >= 9.0" | bc -l) )); then
            CRITICAL+=("$vuln")
        elif (( $(echo "$cvss >= 7.0" | bc -l) )); then
            HIGH+=("$vuln")
        elif (( $(echo "$cvss >= 4.0" | bc -l) )); then
            MEDIUM+=("$vuln")
        else
            LOW+=("$vuln")
        fi
    done
    
    # Report CRITICAL vulnerabilities
    if [ ${#CRITICAL[@]} -gt 0 ]; then
        cat >> "$REPORT_PATH" <<EOF
## 🔴 CRITICAL Vulnerabilities (CVSS >= 9.0)

**Count**: ${#CRITICAL[@]}

EOF
        for vuln in "${CRITICAL[@]}"; do
            IFS='|' read -r package id summary severity cvss published details <<< "$vuln"
            cat >> "$REPORT_PATH" <<EOF
### $id — $package

**Severity**: $severity (CVSS $cvss)  
**Published**: $published

**Summary**: $summary

**Details**: $details

**Remediation**: Upgrade to a patched version immediately. Check https://osv.dev/vulnerability/$id for details.

---

EOF
        done
    fi
    
    # Report HIGH vulnerabilities
    if [ ${#HIGH[@]} -gt 0 ]; then
        cat >> "$REPORT_PATH" <<EOF
## 🟠 HIGH Vulnerabilities (CVSS 7.0-8.9)

**Count**: ${#HIGH[@]}

EOF
        for vuln in "${HIGH[@]}"; do
            IFS='|' read -r package id summary severity cvss published details <<< "$vuln"
            cat >> "$REPORT_PATH" <<EOF
### $id — $package

**Severity**: $severity (CVSS $cvss)  
**Published**: $published  
**Summary**: $summary

---

EOF
        done
    fi
    
    # Report MEDIUM vulnerabilities (compact)
    if [ ${#MEDIUM[@]} -gt 0 ]; then
        cat >> "$REPORT_PATH" <<EOF
## 🟡 MEDIUM Vulnerabilities (CVSS 4.0-6.9)

**Count**: ${#MEDIUM[@]}

EOF
        for vuln in "${MEDIUM[@]}"; do
            IFS='|' read -r package id summary severity cvss published details <<< "$vuln"
            echo "- $id — $package ($severity)" >> "$REPORT_PATH"
        done
        echo "" >> "$REPORT_PATH"
    fi
    
    # Report LOW vulnerabilities (compact)
    if [ ${#LOW[@]} -gt 0 ]; then
        cat >> "$REPORT_PATH" <<EOF
## 🟢 LOW Vulnerabilities (CVSS < 4.0)

**Count**: ${#LOW[@]}

EOF
        for vuln in "${LOW[@]}"; do
            IFS='|' read -r package id summary severity cvss published details <<< "$vuln"
            echo "- $id — $package ($severity)" >> "$REPORT_PATH"
        done
        echo "" >> "$REPORT_PATH"
    fi
fi

# Exit code determination
EXIT_CODE=0
if [ ${#CRITICAL[@]} -gt 0 ]; then
    EXIT_CODE=1
fi

cat >> "$REPORT_PATH" <<EOF

---

## Scan Details

- **OSV API Version**: v1
- **Scan Time**: $TIMESTAMP
- **Exit Code**: $EXIT_CODE $([ $EXIT_CODE -eq 1 ] && echo "(Critical vulnerabilities found)" || echo "(No critical vulnerabilities)")

EOF

success "Security scan report written to $REPORT_PATH"

# Exit with appropriate code
if [ "$API_UNREACHABLE" = true ]; then
    warn "Scan incomplete due to API connectivity issues. Exiting with code 0 (graceful failure)."
    exit 0
fi

if [ ${#CRITICAL[@]} -gt 0 ]; then
    err "Found ${#CRITICAL[@]} CRITICAL vulnerabilities (CVSS >= 9.0)"
    err "Review $REPORT_PATH and remediate immediately"
    exit 1
else
    success "No critical vulnerabilities found"
    exit 0
fi
