# See it run

Three short clips and the screens you will see in your first ten minutes. Every
frame is real ShiftMule output from a run against two Linux hosts; only the host
names, user names and home directory were replaced with `web1.example.com`,
`web2.example.com`, `deploy` and `/home/ops`.

To do the same on your own hosts, follow the [Quickstart](quickstart.md).

## 1. Set up a project and check access

`start` writes an inventory and a harmless first playbook. `hosts` shows how each
host will be reached. `ping` proves the route and the key.

<video controls muted playsinline preload="metadata" poster="assets/tour/setup.png" width="840">
  <source src="assets/tour/setup.mp4" type="video/mp4">
  <a href="assets/tour/setup.mp4">Video: set up a project and check access (14 seconds)</a>
</video>

<img src="assets/tour/shot-start.png" alt="shiftmule start writes inventory.yml and playbooks/hello.yml, then lists the next three commands." width="840">

<img src="assets/tour/shot-ping.png" alt="shiftmule ping all shows the route, key and host key policy for web1 and web2; both are reachable with passwordless sudo." width="840">

When a host cannot be reached, `ping` gives the reason and the fix in place of
the green tick. See [Troubleshooting](troubleshooting.md).

## 2. Lint, dry run, then apply

Without `--apply` nothing connects: you get the exact `ssh` command for every
task on every host. Add `--apply` when the plan reads right.

<video controls muted playsinline preload="metadata" poster="assets/tour/run.png" width="840">
  <source src="assets/tour/run.mp4" type="video/mp4">
  <a href="assets/tour/run.mp4">Video: lint, dry run, then apply (16 seconds)</a>
</video>

<img src="assets/tour/shot-dry.png" alt="Dry run of hello.yml: the full ssh command for each host, a summary of what would run, and the line DRY RUN, no host was contacted." width="840">

<img src="assets/tour/shot-apply.png" alt="Applied run of hello.yml: each host reports its user, name and uptime; the summary shows both hosts ok and where the run record was written." width="840">

Task types and expressions: [Playbooks](playbooks.md).

## 3. One-off commands and the run record

`exec` runs one command on a group. `history` lists applied runs and
`audit verify` recomputes the hash chain to show the record was not edited.

<video controls muted playsinline preload="metadata" poster="assets/tour/record.png" width="840">
  <source src="assets/tour/record.mp4" type="video/mp4">
  <a href="assets/tour/record.mp4">Video: one-off commands and the run record (15 seconds)</a>
</video>

<img src="assets/tour/shot-exec.png" alt="shiftmule exec web --apply -- uptime prints the uptime of web1 and web2 and a summary." width="840">

<img src="assets/tour/shot-audit.png" alt="shiftmule audit verify reports the audit ledger intact with one entry and prints the Merkle root." width="840">

How the ledger works: [Audit ledger](audit-ledger.md).

## A bigger run

The BAR Exam is a stress test on ten mixed Linux endpoints: onboard them, deploy
to all ten, break two on purpose, converge them back and prove every run. It was
recorded under the tool's former name, Local-81, at
[portwright.io/local81](https://portwright.io/local81).

## Next

- [Learn ShiftMule in ten minutes](learn.md)
- [Quickstart](quickstart.md)
- [When to use ShiftMule](when-to-use-shiftmule.md)
