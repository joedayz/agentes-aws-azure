#!/usr/bin/env bash
# Remove the project connection and the role assignments of this lesson.
# Agents, conversations and files are already deleted by each script. Lesson 03 cleanup deletes the search service.
set -euo pipefail
cd "$(dirname "$0")"

for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
for dir in ../../03-ai-search-rag/solution ../../03-ai-search-rag/start; do
  if [ -f "$dir/.search.env" ]; then source "$dir/.search.env"; break; fi
done
: "${ACCOUNT:?Run lesson 01 first}"
PROJECT="support-agents"

az cognitiveservices account project connection delete -g "$RG" -n "$ACCOUNT" --project-name "$PROJECT" \
  --connection-name course-search 2>/dev/null && echo "deleted: connection course-search" || echo "skip: connection"

if [ -n "${SEARCH:-}" ] && az search service show -g "$RG" -n "$SEARCH" >/dev/null 2>&1; then
  SEARCH_ID="$(az search service show -g "$RG" -n "$SEARCH" --query id -o tsv)"
  PROJECT_MI="$(az cognitiveservices account project show -g "$RG" -n "$ACCOUNT" --project-name "$PROJECT" --query identity.principalId -o tsv)"
  for ROLE in "Search Index Data Contributor" "Search Service Contributor"; do
    az role assignment delete --assignee "$PROJECT_MI" --role "$ROLE" --scope "$SEARCH_ID" 2>/dev/null || true
  done
  SEARCH_MI="$(az search service show -g "$RG" -n "$SEARCH" --query identity.principalId -o tsv)"
  ACCOUNT_ID="$(az cognitiveservices account show -g "$RG" -n "$ACCOUNT" --query id -o tsv)"
  [ -n "$SEARCH_MI" ] && az role assignment delete --assignee "$SEARCH_MI" --role "Cognitive Services OpenAI User" \
    --scope "$ACCOUNT_ID" 2>/dev/null || true
  echo "deleted: role assignments"
fi

# Leftover agents from interrupted runs (normal runs delete their own).
"${PYTHON:-../../../.venv/bin/python}" - <<'PY' 2>/dev/null || true
import sys
sys.path.insert(0, ".")
from config import get_project
project = get_project()
for agent in project.agents.list():
    if agent.name.startswith("course-"):
        for v in list(project.agents.list_versions(agent_name=agent.name)):
            project.agents.delete_version(agent_name=agent.name, agent_version=v.version)
        print("deleted leftover agent:", agent.name)
PY
