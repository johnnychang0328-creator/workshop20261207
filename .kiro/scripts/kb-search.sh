#!/bin/bash
# Knowledge Base Search Tool
# Search across steering docs, skills, and internal documentation

QUERY="$1"

# Color codes
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

if [ -z "$QUERY" ]; then
    echo "Usage: ./kb-search.sh <query>"
    echo ""
    echo "Examples:"
    echo "  ./kb-search.sh 'dependency versions'"
    echo "  ./kb-search.sh 'review gate'"
    echo "  ./kb-search.sh 'IAM policy'"
    echo "  ./kb-search.sh 'skill freshness'"
    exit 1
fi

echo -e "${CYAN}🔍 Searching knowledge base for: ${GREEN}$QUERY${NC}"
echo ""

# Determine which search command to use
if command -v rg &> /dev/null; then
    SEARCH_CMD="rg --ignore-case --heading --line-number --color always"
    echo -e "${GREEN}✓${NC} Using ripgrep for fast search"
elif command -v grep &> /dev/null; then
    SEARCH_CMD="grep -rinH --color=always"
    echo -e "${YELLOW}⚠${NC} Using grep (install ripgrep for faster searches: brew install ripgrep)"
else
    echo "Error: Neither ripgrep nor grep found"
    exit 1
fi

echo ""

# Navigate to project root (assuming script is in .kiro/scripts/)
SCRIPT_DIR="$(dirname "$0")"
PROJECT_ROOT="$SCRIPT_DIR/../.."
cd "$PROJECT_ROOT" || exit 1

# Search steering docs
echo -e "${CYAN}📚 Steering Docs:${NC}"
STEERING_RESULTS=$($SEARCH_CMD "$QUERY" .kiro/steering/ 2>/dev/null | head -30)
if [ -n "$STEERING_RESULTS" ]; then
    echo "$STEERING_RESULTS"
else
    echo "  No matches found"
fi

echo ""

# Search skills
echo -e "${CYAN}💡 Skills:${NC}"
SKILLS_RESULTS=$($SEARCH_CMD "$QUERY" .kiro/skills/ 2>/dev/null | head -30)
if [ -n "$SKILLS_RESULTS" ]; then
    echo "$SKILLS_RESULTS"
else
    echo "  No matches found"
fi

echo ""

# Search internal docs
echo -e "${CYAN}📖 Internal Docs:${NC}"
DOCS_RESULTS=$($SEARCH_CMD "$QUERY" .kiro/docs/ 2>/dev/null | head -20)
if [ -n "$DOCS_RESULTS" ]; then
    echo "$DOCS_RESULTS"
else
    echo "  No matches found"
fi

echo ""

# Search agents (optional)
echo -e "${CYAN}🤖 Agent Configs:${NC}"
AGENT_RESULTS=$($SEARCH_CMD "$QUERY" .kiro/agents/*.md 2>/dev/null | head -20)
if [ -n "$AGENT_RESULTS" ]; then
    echo "$AGENT_RESULTS"
else
    echo "  No matches found"
fi

echo ""
echo -e "${GREEN}✓${NC} Search complete"
echo ""
echo -e "${YELLOW}💡 Tip:${NC} Use quotes for multi-word queries: ./kb-search.sh 'review gate'"
