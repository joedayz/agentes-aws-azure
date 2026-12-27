#!/usr/bin/env bash
# Destroy everything this lesson deployed (Runtime, Memory, Gateway) and keep the project files.
# `agentcore remove all` empties agentcore.json, so the file is restored afterwards.
set -euo pipefail
cd "$(dirname "$0")/SupportAgent"

cp agentcore/agentcore.json /tmp/agentcore.json.course-backup
agentcore remove all --yes
agentcore deploy --yes            # deploying an empty project deletes the CloudFormation stack
cp /tmp/agentcore.json.course-backup agentcore/agentcore.json
echo "AgentCore resources deleted. The CDKToolkit bootstrap stack is kept."
