# Guided setup

`shiftmule init --guided` is the cleanest way to start a new project.

## What it asks

The interview walks through one bounded first-deploy path:

- project name
- default scope name
- local source directory
- remote target directory
- target host list
- rsync options
- backup behavior
- max parallel workers
- optional log hosts and log paths

## What it writes

At the end, ShiftMule writes:

- `.shiftmule/config.ini` — current runtime config used by the Phase 1 commands
- `.shiftmule/config.yaml` — human-friendly mirror of the same setup
- `.shiftmule/state/<scope>.json`
- `.shiftmule/plans/`, `.shiftmule/runs/`, and `.shiftmule/logs/`

## Typical flow

```bash
cd /path/to/project
shiftmule init --guided
shiftmule doctor
shiftmule plan --summary
```

## Notes

- If the source path does not exist yet, ShiftMule can keep it as a placeholder.
- If the preview looks wrong, choose `edit` and run through the interview again.
- For a first live deploy, keep backups on and worker count low.
