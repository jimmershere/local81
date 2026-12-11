# Troubleshooting

Start with the command that explains itself:

```bash
shiftmule ping HOST        # route, key/certificate, sudo, the error, a suggested fix
shiftmule lint PLAYBOOK    # every structural problem, before any host is touched
```

## Reaching hosts

| `ping` says | Cause | Fix |
| --- | --- | --- |
| `Permission denied (publickey…)` | The host does not accept this key or certificate. | `shiftmule keys copy --hosts HOST --execute`, or check `shiftmule ca status` — the certificate may be expired or lack the login user as a principal. |
| `Host key verification failed` | The host's key is not in `known_hosts`. | On a trusted network: `ssh-keyscan -H ADDRESS >> ~/.ssh/known_hosts` after checking the fingerprint. Or set `host_key_checking: accept-new` on that host for first enrolment. |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | The host key differs from the pinned one. | Find out why (rebuild? impostor?) before removing the old key. |
| `Could not resolve hostname` | The name does not resolve from the control node. | Fix `address:` in the inventory, or DNS. |
| `Connection timed out` / `No route to host` | Host down, wrong address, firewall, or a jump is needed. | Check `shiftmule hosts` shows the route you expect; add `jump:`. |
| `Connection refused` | sshd is not listening on that port. | Check `port:`; start sshd. |
| `certificate …: EXPIRED` | The certificate's validity window has passed. | `shiftmule ca sign --execute`. |
| reachable, but `passwordless sudo: no` | `become: true` tasks will fail. | Add the sudoers drop-in shown in [setup-guide.md](setup-guide.md). |

It works with plain `ssh HOST` but not with ShiftMule: your `~/.ssh/config`
supplies something the inventory does not. `ping` prints the exact `ssh` command
it used — compare the two. Usually the inventory needs `user:`, `port:`,
`identity:` or `jump:`.

It works with ShiftMule but the wrong key is used: keys offered by `~/.ssh/config`
for that host name are tried as well as the inventory's. Check which one the
host accepted in its auth log.

## Playbooks

| Message | Meaning |
| --- | --- |
| `'web' is an inventory pattern but no inventory was found` | Create `inventory.yml` (`shiftmule start`) or pass `-i`. |
| `no host or group matches 'wbe'` | A typo in `hosts:` or `--limit`. The message lists the known names. |
| `undefined variable 'x'` | Pass `--var x=…`, add it under `vars:`, export it, or write `{{ x \| default('…') }}`. |
| `unsupported filter` / `Jinja statement blocks … are not supported` | Only the small expression language in [playbooks.md](playbooks.md) is understood — this is not Jinja2. |
| `expected exactly one task type` | A task has two of `shell`, `sync`, … or none. Split it. |
| `pause: not a tty and --yes not given; refusing` | An unattended run hit a `pause`. Add `--yes`. |
| `passwordless sudo is not configured for …` | The task used `become: true`; the message prints the two commands to run on the host. |
| `… failed (rc=124)` | The task's `timeout:` expired. |
| every host says `planned` and nothing happened | That was a dry run. Add `--apply`. |
| `sync` reports `already in sync` | Correct: nothing differed, so nothing was sent. |

`exec` runs the wrong command or complains about arguments: put `--` before the
command — `shiftmule exec web --apply -- df -h`.

## Certificates

| Symptom | Fix |
| --- | --- |
| `ca trust` says `sshd_config does not Include /etc/ssh/sshd_config.d/` | Add `TrustedUserCAKeys /etc/ssh/shiftmule_user_ca.pub` to that host's `sshd_config` by hand and reload sshd. |
| `ca trust` says another `TrustedUserCAKeys` line wins | The host already trusts a different CA file. Add ShiftMule's public key to that file instead; sshd honours only the first such line. |
| `ca init` refuses: no terminal to ask for a passphrase | Run it in a terminal, or pass `--no-passphrase` and protect the CA directory another way. |
| Login works for one user but not another | The certificate's principals must include the login user: `shiftmule ca sign --principals a,b --execute`. |

## Plans and deploys

### `shiftmule doctor` reports missing binaries
Install or expose these on `PATH`:

- ssh
- rsync
- find
- sha256sum
- bash
- python3

Then rerun:

```bash
shiftmule doctor
```

### Guided setup stops before writing config
Usually one of these was missing:

- source directory
- target directory
- server list

Run `shiftmule init --guided` again and complete the missing answer.

### The source path does not exist yet
ShiftMule can keep a placeholder path in the config, but that is a warning sign. Confirm the real source path before a live deploy.

### `shiftmule plan --summary` shows zero files
Check:

- the source directory is correct
- files actually exist there
- scope filters are not excluding your target scope
- last-success state is not filtering out everything unexpectedly

### `shiftmule deploy` says it cannot find the plan file
Use the full path to the plan JSON, for example:

```bash
shiftmule deploy --plan .shiftmule/plans/<plan-id>.plan.json --scope main
```

### `shiftmule deploy` says no matching scopes were found
The `--scope` value must match a scope present in the plan. Recheck the scope name in `.shiftmule/config.ini` or `.shiftmule/config.yaml`, or regenerate the plan.

### A deploy step fails
ShiftMule writes the failing step into the latest run record. Inspect:

- terminal output
- `.shiftmule/runs/<run-id>/run.json`

Common causes:

- bad SSH access
- wrong target path
- missing remote directories
- rsync option mismatch

### Status is empty
If `shiftmule status` shows no completed runs yet, you have not run deploy successfully in this project. Start with:

```bash
shiftmule plan --summary
shiftmule deploy --plan .shiftmule/plans/<plan-id>.plan.json --dry-run
```

### I want the safest first deploy possible
Use all of these together:

- backups enabled
- `max_parallel = 1`
- `shiftmule deploy --dry-run`
- `shiftmule deploy --fail-fast`

### `shiftmule pull` does not target the hosts I expected
Check:

- the scope name is correct
- the config or profile actually contains those hosts
- `--hosts` uses a comma-separated host list
- use `--dry-run` first before assuming ShiftMule will pull what you meant

### `shiftmule diag` feels too broad for a first try
Start smaller:

- pass one host with `--hosts`
- use `--dry-run`
- add `--pid` only when you know the target process
- keep duration short, for example `--duration 20s`


### `shiftmule db doctor` says no targets matched
Add `[database "NAME"]` sections to `.shiftmule/config.ini` or a `databases:` mapping in `.shiftmule/config.yaml`. Make sure each target has `engine = oracle19c`, `engine = postgres17`, or `engine = sqlite`, and that `enabled` is not set to `false`.

### `shiftmule db` reports missing Oracle or PostgreSQL tools
Oracle and PostgreSQL support wraps installed CLIs. Install the relevant client tools on the operator or managed host:

- Oracle: SQL*Plus or SQLcl, RMAN, Data Pump, ADRCI, listener tools, AHF/ORAchk where supportable
- PostgreSQL: `psql`, `pg_dump`, `pg_basebackup`, Barman or pgBackRest, exporters, pgBadger

Missing tools are warnings unless a live operational workflow depends on them.

### `shiftmule db backup` did not create a SQLite backup
SQLite backups require both an explicit destination and execution approval:

```bash
shiftmule db backup --target local-cache --backup-path .shiftmule/db/local-cache.bak --execute
```

Without `--execute`, ShiftMule only writes a backup plan.

### `shiftmule compliance report` exits nonzero
By default, `report` exits nonzero when a failed finding is `high` or `critical`. To review findings without failing the command, run:

```bash
shiftmule compliance report --fail-on never
```

To reduce noise while reviewing gaps, add `--no-include-passed`.

### Where to look when confused
In order:

1. `shiftmule doctor`
2. `shiftmule status`
3. latest plan JSON
4. latest run JSON
5. this troubleshooting guide
