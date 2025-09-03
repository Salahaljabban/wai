#!/bin/bash
# Fix script for ai-agent ICUBE_MODULAR_DATA_DIR issue

# Navigate to the Trae server directory
cd ~/.trae-server/bin/stable-8fe6088bdb0697eec2662377a7abd7f9791493c6

# Create data directory if it doesn't exist
mkdir -p data/ai-agent

# Backup the original start.sh
cp modules/ai-agent/start.sh modules/ai-agent/start.sh.backup

# Fix the start.sh script to set default ICUBE_MODULAR_DATA_DIR
sed -i '/^else$/a\    # Set default ICUBE_MODULAR_DATA_DIR if not provided\n    if [ -z "$ICUBE_MODULAR_DATA_DIR" ]; then\n        export ICUBE_MODULAR_DATA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../../data"\n    fi' modules/ai-agent/start.sh

# Also ensure the data directory exists
mkdir -p "$ICUBE_MODULAR_DATA_DIR/ai-agent"

echo "Fixed ai-agent start.sh script"
echo "ICUBE_MODULAR_DATA_DIR will default to: $(pwd)/data"

# Restart the Trae server
echo "Restarting Trae server..."
export ICUBE_MODULAR_DATA_DIR=$(pwd)/data
./node index.js