# Local-81
![Local 81 — Orchestration Software. An operator in a Local 81 cap and tee holds a laptop on the Traverse City waterfront at sunset, beside cherry crates. Locals only.](docs/assets/local81-emblem.png)

[![CI](https://github.com/jimmershere/local81/actions/workflows/ci.yml/badge.svg)](https://github.com/jimmershere/local81/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue.svg)](pyproject.toml)

**Operators’ Local-81 — plan, deploy, audit, hold the line.**

Local-81 runs your work on other machines over plain **SSH + rsync**, with **no agent or daemon on your hosts**. Describe your hosts once, write a playbook you can read top to bottom, and see exactly what a run would do before it does anything. Every applied run is recorded in a tamper-evident audit ledger.

## Ten-minute start

```bash
local81 start --hosts web1.example.com,web2.example.com --user deploy
local81 ping all                           # can I reach them — and if not, why?
local81 run playbooks/hello.yml            # dry run: prints every command
local81 run playbooks/hello.yml --apply    # do it
```

That is the whole loop. **[docs/learn.md](docs/learn.md)** walks through it and
includes a cheat sheet and an Ansible-to-Local-81 mapping.

## A playbook

```yaml
name: web-release
hosts: web
vars: {release: "2026.12"}
tasks:
  - name: push the build
    sync: {src: ./dist/, dest: "/srv/app/{{ release }}"}
  - name: confirm
    pause: {prompt: "Restart app on {{ host.name }}?"}
  - name: restart
    shell: systemctl restart app
    become: true
```

```bash
local81 lint playbooks/web-release.yml
local81 run  playbooks/web-release.yml --apply --limit web1    # one host first
local81 run  playbooks/web-release.yml --apply --forks 5       # then the rest
local81 exec web --apply -- uptime                             # one-off command
```

## Reaching your hosts

| Setup | Inventory | Commands |
| --- | --- | --- |
| A key | `identity: ~/.ssh/id_ed25519` | `local81 keys ensure --execute`, `local81 keys copy --hosts … --execute` |
| Through a jump server | `jump: bastion` | none — your key never leaves the control node |
| Short-lived certificates | `certificate: ~/.ssh/id_ed25519-cert.pub` | `local81 ca init`, `ca trust all`, `ca sign` (each with `--execute`) |

Details: **[docs/ssh-access.md](docs/ssh-access.md)**.

## What's inside

- **Playbooks and ad-hoc commands** — `run`, `lint`, `hosts`, `exec`, `ping`, `start`: seven task types and a strict `{{ expression }}` language. Dry run is the default; `--apply` executes.
- **Inventory, jump servers, certificates** — hosts and groups named once; `jump:` for bastions; `local81 ca` for an SSH certificate authority.
- **Desired-state deploy and repair** — `plan`, `deploy`, `rollback`; `deploy --check` detects drift and a converge run repairs only what moved, content-addressed by sha256.
- **Tamper-evident audit ledger** — every applied run is hash-chained and Merkle-rooted. `audit verify` recomputes the chain, `audit prove` gives an inclusion proof, `audit emit` POSTs a signed receipt.
- **Secrets never at rest** — config holds *references* (`env://`, `bao://`, `sops://`, `delinea://`), never literals; run records never contain task output.
- **Web UI and automation** — render a [Semaphore](https://semaphoreui.com) front end or n8n workflows. The CLI stays the engine.
- **Compliance and databases** — read-only NIST/CMS-mapped checks with advisory hardening plans, and safe `db doctor`/`backup`/`audit` for PostgreSQL 17, Oracle 19c and SQLite.

## Two ways to work

| Use a **playbook** (`local81 run`) when… | Use a **plan** (`local81 plan` / `deploy`) when… |
| --- | --- |
| the work is a sequence of steps: sync, command, check, report | the work is "make these files match" |
| you want it readable as a runbook | you want drift detection, convergence and `rollback` |
| it mixes local and remote steps | you want rolling batches with a failure threshold |

Most people start with playbooks. The plan-based path starts at
[docs/first-deploy-walkthrough.md](docs/first-deploy-walkthrough.md).

## Install

Requires Python 3.12+, `ssh` and `rsync` on the control node (plan-based deploys
also use `bash`, `find` and `sha256sum`). Targets need `sshd`, `rsync` and a shell.

```bash
git clone https://github.com/jimmershere/local81.git && cd local81
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/local81 --help
```

Put it on your `PATH` with `ln -s "$PWD/.venv/bin/local81" ~/.local/bin/local81`.
Debian/RPM packages and a pip-free zipapp for air-gapped networks are under
`packaging/` (see below).

## Documentation

| Read | For |
| --- | --- |
| [docs/learn.md](docs/learn.md) | The ten-minute introduction and cheat sheet |
| [docs/playbooks.md](docs/playbooks.md) | Task types, attributes, expressions, run records |
| [docs/ssh-access.md](docs/ssh-access.md) | Inventory, keys, jump servers, certificates |
| [docs/commands.md](docs/commands.md) | Every command, option, exit code and environment variable |
| [docs/troubleshooting.md](docs/troubleshooting.md) | When something does not work |
| [docs/index.md](docs/index.md) | Everything else: plans, fleet deploys, secrets, scheduling, audit, UI |

## See it run — the BAR Exam

A live, run-it-on-your-own-hardware stress test: Local-81 manages **10 heterogeneous Linux endpoints** — onboard them, deploy a release to all ten, break two on purpose, converge them back, and prove every run with the audit ledger.

**▶ Live demo & captured run — [portwright.io/local81](https://portwright.io/local81)**

Every panel on that page is real captured output (5–10s clips): deploy to ten hosts over SSH+rsync, drift detection & repair, and `audit verify` / `prove` / `emit`.

## The name: a tribute to Local 81

This software is named **Local 81** in honor of the real **Local 81** — the bakery union local at the **Chef Pierre** plant in **Traverse City, Michigan** — the storied pie bakery (founded in 1922 and famous in the Cherry Capital of the World) where the members of Local 81 ran the line for many years.

We borrowed that union-hall ethos on purpose. A deployment tool, like a bakery floor, runs on the same values the Local stood for: skilled hands, dependable shifts, plans you can read, and work you can hand to the next operator with confidence. Every run is **union made** — planned, audited, and accountable. Calling it Local 81 keeps that heritage of organized, careful, take-pride-in-the-work labor at the center of the tool.

Support the line: Local-81 tee and mug runs may be offered for the Union Locals morale and welfare fund.

Feedback, issues, and borrowed workflow ideas are welcome — especially if they help make Local-81 simpler, tougher, and easier for another operator to trust.

## Verify a fresh clone

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .[dev]
make test
make python-test
make quality
```

`make test` runs Python compile checks and the baseline shell regression suite. `make python-test` runs the pytest suite. `make quality` runs compile, lint, format, pytest and repository security gates. See `CONTRIBUTING.md`.

## Install package builds

Debian/Ubuntu and RHEL-style package scaffolds live under `packaging/`.

See:
- `packaging/deb/README.md`
- `packaging/deb/build-deb.sh`
- `packaging/rpm/README.md`
- `packaging/rpm/local81.spec`
- `packaging/rpm/build-rpm.sh`

Both package formats install Local-81 as an application bundle under `/opt/local81`,
expose `/usr/bin/local81`, ship `/etc/local81/local81.ini.example`, and require a
Python 3.12 runtime on the target system.
