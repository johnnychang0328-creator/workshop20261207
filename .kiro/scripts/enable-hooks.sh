#!/bin/bash
# Enable hooks for Linux/Mac platforms
# This script enables .sh hooks and disables .ps1 hooks

set -e

echo "🔍 Detecting platform..."
if [[ "$OSTYPE" == "linux-gnu"* ]] || [[ "$OSTYPE" == "darwin"* ]]; then
    echo "✅ Linux/Mac detected"
else
    echo "❌ This script is for Linux/Mac only"
    echo "💡 Windows hooks are already enabled (.ps1 files)"
    exit 1
fi

# Navigate to hooks directory
HOOKS_DIR="$(dirname "$0")/../hooks"
cd "$HOOKS_DIR" || exit 1

echo ""
echo "🔧 Enabling shell hooks (.sh)..."
ENABLED_COUNT=0
for hook in *.sh.disabled; do
    if [ -f "$hook" ]; then
        enabled_name="${hook%.disabled}"
        mv "$hook" "$enabled_name"
        chmod +x "$enabled_name"
        echo "  ✓ Enabled: $enabled_name"
        ((ENABLED_COUNT++))
    fi
done

echo ""
echo "🔒 Disabling PowerShell hooks (.ps1)..."
DISABLED_COUNT=0
for hook in *.ps1; do
    if [ -f "$hook" ]; then
        mv "$hook" "$hook.disabled"
        echo "  ✓ Disabled: $hook (now $hook.disabled)"
        ((DISABLED_COUNT++))
    fi
done

echo ""
echo "✅ Hook configuration complete!"
echo "   Enabled:  $ENABLED_COUNT shell hooks (.sh)"
echo "   Disabled: $DISABLED_COUNT PowerShell hooks (.ps1 → .ps1.disabled)"
echo ""
echo "💡 Hooks are now configured for Linux/Mac"
