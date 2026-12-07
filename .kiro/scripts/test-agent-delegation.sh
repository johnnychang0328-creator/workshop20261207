#!/bin/bash
# Agent Delegation Test
# Verify agent configuration consistency across the system

set -e

# Color codes
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

echo -e "${CYAN}🧪 Testing agent delegation configuration...${NC}"
echo ""

# Navigate to project root
SCRIPT_DIR="$(dirname "$0")"
PROJECT_ROOT="$SCRIPT_DIR/../.."
cd "$PROJECT_ROOT" || exit 1

# Check dependencies
if ! command -v jq &> /dev/null; then
    echo -e "${RED}❌ jq is required but not installed${NC}"
    echo "Install: brew install jq (macOS) or apt-get install jq (Linux)"
    exit 1
fi

FAILED=0

# Test 1: Check architect.json exists and is valid JSON
echo -e "${CYAN}Test 1: Architect configuration${NC}"
if [ ! -f ".kiro/agents/architect.json" ]; then
    echo -e "${RED}❌ architect.json not found${NC}"
    ((FAILED++))
else
    if jq empty .kiro/agents/architect.json 2>/dev/null; then
        echo -e "${GREEN}✓${NC} architect.json is valid JSON"
    else
        echo -e "${RED}❌ architect.json is not valid JSON${NC}"
        ((FAILED++))
    fi
fi

echo ""

# Test 2: Extract availableAgents from architect.json
echo -e "${CYAN}Test 2: Available agents consistency${NC}"
AVAILABLE_AGENTS=$(jq -r '.availableAgents[]' .kiro/agents/architect.json 2>/dev/null | sort)

if [ -z "$AVAILABLE_AGENTS" ]; then
    echo -e "${RED}❌ No availableAgents found in architect.json${NC}"
    ((FAILED++))
else
    echo "Available agents in architect.json:"
    echo "$AVAILABLE_AGENTS" | sed 's/^/  /'
fi

echo ""

# Test 3: Find all agent config files
echo -e "${CYAN}Test 3: Agent config files${NC}"
AGENT_FILES=$(ls .kiro/agents/*.json 2>/dev/null | grep -v architect.json | xargs -n1 basename | sed 's/.json$//' | sort)

if [ -z "$AGENT_FILES" ]; then
    echo -e "${RED}❌ No agent config files found${NC}"
    ((FAILED++))
else
    echo "Agent config files:"
    echo "$AGENT_FILES" | sed 's/^/  /'
fi

echo ""

# Test 4: Compare lists
echo -e "${CYAN}Test 4: Consistency check${NC}"
DIFF=$(diff <(echo "$AVAILABLE_AGENTS") <(echo "$AGENT_FILES") || true)

if [ -z "$DIFF" ]; then
    echo -e "${GREEN}✓${NC} Agent delegation config is consistent"
else
    echo -e "${RED}❌ Mismatch between architect.json and agent configs:${NC}"
    echo "$DIFF"
    ((FAILED++))
fi

echo ""

# Test 5: Check each agent has system prompt (.md file)
echo -e "${CYAN}Test 5: Agent system prompts${NC}"
PROMPT_MISSING=0

for agent in $AGENT_FILES; do
    if [ -f ".kiro/agents/$agent.md" ]; then
        echo -e "${GREEN}✓${NC} $agent.md exists"
    else
        echo -e "${RED}❌${NC} $agent.md missing"
        ((PROMPT_MISSING++))
        ((FAILED++))
    fi
done

if [ $PROMPT_MISSING -eq 0 ]; then
    echo -e "${GREEN}✓${NC} All agent system prompts exist"
fi

echo ""

# Test 6: Check orchestration-rules.md references all agents
echo -e "${CYAN}Test 6: Orchestration rules documentation${NC}"
ORCHESTRATION_MISSING=0

for agent in $AGENT_FILES; do
    if grep -q "role.*$agent\|role: $agent" .kiro/steering/orchestration-rules.md 2>/dev/null; then
        echo -e "${GREEN}✓${NC} $agent documented in orchestration-rules.md"
    else
        echo -e "${RED}❌${NC} $agent missing from orchestration-rules.md"
        ((ORCHESTRATION_MISSING++))
        ((FAILED++))
    fi
done

if [ $ORCHESTRATION_MISSING -eq 0 ]; then
    echo -e "${GREEN}✓${NC} All agents documented in orchestration-rules.md"
fi

echo ""

# Test 7: Check REGISTRY.md consistency
echo -e "${CYAN}Test 7: Agent registry${NC}"
if [ ! -f ".kiro/agents/REGISTRY.md" ]; then
    echo -e "${YELLOW}⚠${NC} REGISTRY.md not found (optional)"
else
    REGISTRY_MISSING=0
    
    for agent in $AGENT_FILES; do
        if grep -qi "### [0-9]*\. $agent\|^### $agent" .kiro/agents/REGISTRY.md; then
            echo -e "${GREEN}✓${NC} $agent in REGISTRY.md"
        else
            echo -e "${RED}❌${NC} $agent missing from REGISTRY.md"
            ((REGISTRY_MISSING++))
            ((FAILED++))
        fi
    done
    
    if [ $REGISTRY_MISSING -eq 0 ]; then
        echo -e "${GREEN}✓${NC} All agents in REGISTRY.md"
    fi
fi

echo ""

# Test 8: Check trustedAgents configuration
echo -e "${CYAN}Test 8: Trusted agents${NC}"
TRUSTED_AGENTS=$(jq -r '.trustedAgents[]' .kiro/agents/architect.json 2>/dev/null | sort)

if [ -z "$TRUSTED_AGENTS" ]; then
    echo -e "${YELLOW}⚠${NC} No trustedAgents configured (all agents can delegate to each other)"
else
    echo "Trusted agents:"
    echo "$TRUSTED_AGENTS" | sed 's/^/  /'
    
    # Check if trustedAgents is a subset of availableAgents
    for trusted in $TRUSTED_AGENTS; do
        if echo "$AVAILABLE_AGENTS" | grep -q "^$trusted$"; then
            echo -e "${GREEN}✓${NC} $trusted is in availableAgents"
        else
            echo -e "${RED}❌${NC} $trusted not in availableAgents"
            ((FAILED++))
        fi
    done
fi

echo ""

# Summary
echo -e "${CYAN}═══════════════════════════════════${NC}"
if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}✅ All tests passed${NC}"
    echo -e "${GREEN}Agent delegation configuration is consistent${NC}"
    exit 0
else
    echo -e "${RED}❌ $FAILED test(s) failed${NC}"
    echo -e "${YELLOW}Fix the issues above before proceeding${NC}"
    exit 1
fi
