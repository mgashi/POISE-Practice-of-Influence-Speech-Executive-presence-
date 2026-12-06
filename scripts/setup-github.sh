#!/usr/bin/env bash
# One-time repository setup: merge rules, branch protection, environments, labels.
# Run as a repository admin with the GitHub CLI logged in:
#   ./scripts/setup-github.sh <owner/repo> <hf-staging-space> <hf-production-space>
# Example:
#   ./scripts/setup-github.sh mgashi/POISE-Practice-of-Influence-Speech-Executive-presence- \
#       mgashi/poise-staging mgashi/poise
# Safe to re-run. Afterwards add the HF_TOKEN secret to both environments:
#   gh secret set HF_TOKEN --env staging    --repo <owner/repo>
#   gh secret set HF_TOKEN --env production --repo <owner/repo>
set -euo pipefail

REPO="${1:?usage: setup-github.sh <owner/repo> <hf-staging-space> <hf-production-space>}"
STAGING_SPACE="${2:?missing Hugging Face staging Space id}"
PROD_SPACE="${3:?missing Hugging Face production Space id}"
OWNER="${REPO%%/*}"

echo "==> Merge settings (squash only, PR title as commit, auto-delete branches)"
gh api -X PATCH "repos/$REPO" \
  -F allow_squash_merge=true -F allow_merge_commit=false -F allow_rebase_merge=false \
  -F allow_auto_merge=true -F delete_branch_on_merge=true \
  -f squash_merge_commit_title=PR_TITLE -f squash_merge_commit_message=PR_BODY >/dev/null

echo "==> Let GitHub Actions open release pull requests"
gh api -X PUT "repos/$REPO/actions/permissions/workflow" \
  -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true >/dev/null

echo "==> Protect main"
gh api -X PUT "repos/$REPO/branches/main/protection" --input - >/dev/null <<JSON
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["Lint & type check", "Tests (py3.10)", "Tests (py3.12)", "Docker image", "Conventional commit title"]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "required_approving_review_count": 0,
    "dismiss_stale_reviews": true
  },
  "restrictions": null,
  "required_linear_history": true,
  "required_conversation_resolution": true,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON

echo "==> Environments"
OWNER_ID="$(gh api "users/$OWNER" --jq .id)"
gh api -X PUT "repos/$REPO/environments/staging" >/dev/null
gh api -X PUT "repos/$REPO/environments/production" --input - >/dev/null <<JSON
{
  "reviewers": [{ "type": "User", "id": $OWNER_ID }],
  "deployment_branch_policy": { "protected_branches": true, "custom_branch_policies": false }
}
JSON

set_var() { # env name value
  gh api -X POST "repos/$REPO/environments/$1/variables" -f name="$2" -f value="$3" >/dev/null 2>&1 \
    || gh api -X PATCH "repos/$REPO/environments/$1/variables/$2" -f value="$3" >/dev/null
}
set_var staging HF_SPACE_ID "$STAGING_SPACE"
set_var production HF_SPACE_ID "$PROD_SPACE"

echo "==> Labels"
label() { # name color description
  gh api -X POST "repos/$REPO/labels" -f name="$1" -f color="$2" -f description="$3" >/dev/null 2>&1 \
    || gh api -X PATCH "repos/$REPO/labels/$(jq -rn --arg n "$1" '$n|@uri')" -f color="$2" -f description="$3" >/dev/null
}
label "type: bug"            d73a4a "Something is not working"
label "type: feature"        a2eeef "New feature or request"
label "type: chore"          cfd3d7 "Maintenance, tooling, dependencies"
label "pillar: negotiation"  1d76db "Negotiation Arena"
label "pillar: composure"    0e8a16 "Calm and Slow"
label "pillar: leadership"   5319e7 "Leader Voice"
label "pillar: foundation"   bfd4f2 "Agents, voice analytics, scoring, progress"
label "status: triage"       fbca04 "Needs review"
label "status: ready"        0e8a16 "Ready to be worked on"
label "status: blocked"      b60205 "Waiting on something"

echo "Done. Next: add the HF_TOKEN secret to the staging and production environments."
