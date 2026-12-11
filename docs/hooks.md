# ShiftMule hooks

ShiftMule looks for optional shell hooks in `.shiftmule/hooks/`.

## Supported hooks

- `pre-deploy.sh`
- `post-deploy.sh`

## Behavior

- If `pre-deploy.sh` exists, ShiftMule runs it before any deploy steps.
- A non-zero `pre-deploy.sh` exit code aborts the deploy.
- If `post-deploy.sh` exists, ShiftMule runs it after the deploy finishes.
- A non-zero `post-deploy.sh` exit code is logged as a warning and does not fail the deploy.

## Environment

ShiftMule exports:

- `SHIFTMULE_PLAN`
- `SHIFTMULE_RUN_ID`
- `SHIFTMULE_PROFILE`
- `SHIFTMULE_DEPLOY_RC` (post hook only)

## Listing hooks

```bash
shiftmule hooks
```

## Example

```bash
mkdir -p .shiftmule/hooks
cat > .shiftmule/hooks/pre-deploy.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
echo "preflight checks"
EOF
chmod +x .shiftmule/hooks/pre-deploy.sh
```
