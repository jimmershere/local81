# ShiftMule

<img src="assets/shiftmule-hero.png" alt="ShiftMule. Agentless deployment and runbooks for Linux fleets. Check the plan. Run the job. Leave a record. With Grady, the runbook mule." width="840">

ShiftMule runs your work on other machines over plain SSH and rsync, with nothing
installed on them. Describe your hosts once, write a playbook you can read top to
bottom, see exactly what a run would do before it does anything, and keep a
tamper-evident record afterwards.

ShiftMule was called Local-81 until December 2026; the `local81` command still works.

## Start here
- [Learn ShiftMule in ten minutes](learn.md)
- [Quickstart](quickstart.md)
- [Setup guide](setup-guide.md)
- [Troubleshooting](troubleshooting.md)
- [When to use ShiftMule](when-to-use-shiftmule.md)

## Orchestrate hosts
- [Playbooks](playbooks.md) — task types, expressions, run records
- [SSH access](ssh-access.md) — inventory, keys, jump servers, certificates
- [Scheduling & triggers](scheduling.md)

## Deploy files
- [First deploy walkthrough](first-deploy-walkthrough.md)
- [Guided setup](guided-setup.md)
- [Plan schema (v2)](plan-schema.md) · [Config schema](config-schema.md)
- [Desired-state convergence](desired-state.md)
- [Fleet execution](fleet.md) — rolling batches, failure thresholds
- [Connectors](connectors.md) · [Hooks](hooks.md) · [Profiles](profiles.md)
- [Rollback & run GC](rollback.md)

## Prove and protect
- [Audit ledger](audit-ledger.md)
- [Secrets](secrets.md)
- [Command execution safety](command-execution-safety.md)

## Reference
- [Command reference](commands.md) — every command, option, exit code, environment variable
- [Web UI: Semaphore & n8n](ui-semaphore-n8n.md)

<p align="center">
  <img src="assets/shiftmule-slogan.png" alt="Don't be an @$$. ShiftMule it." width="560">
</p>
