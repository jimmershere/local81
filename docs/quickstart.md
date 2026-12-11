# ShiftMule quickstart

<img src="assets/shiftmule-wordmark.png" alt="ShiftMule" width="420">

From nothing to a run on a real host in about ten minutes. For the reasoning
behind each step, read [learn.md](learn.md); for every option,
[commands.md](commands.md).

## 1. Install

```bash
git clone https://github.com/jimmershere/shiftmule.git && cd shiftmule
python3 -m venv .venv && .venv/bin/pip install -e .
ln -s "$PWD/.venv/bin/shiftmule" ~/.local/bin/shiftmule
shiftmule --help
```

Needs Python 3.12+, `ssh` and `rsync`. Hosts need `sshd`, `rsync` and a shell.

## 2. Create a project

```bash
mkdir ~/ops && cd ~/ops
shiftmule start --hosts web1.example.com,web2.example.com --user deploy
```

Writes `inventory.yml` and `playbooks/hello.yml`.

## 3. Get access

```bash
shiftmule keys ensure --execute                                   # create a key if you have none
shiftmule keys copy --hosts web1.example.com,web2.example.com --execute
shiftmule ping all
```

`ping` must say `reachable` for every host before you go on. If it does not, it
tells you why and what to do. Hosts behind a bastion, or certificates instead of
keys: [ssh-access.md](ssh-access.md).

## 4. Dry run, then run

```bash
shiftmule run playbooks/hello.yml            # prints the exact commands; connects to nothing
shiftmule run playbooks/hello.yml --apply
```

## 5. Write your own playbook

Copy `playbooks/hello.yml`, change the tasks, then:

```bash
shiftmule lint playbooks/mine.yml
shiftmule run  playbooks/mine.yml --limit web1 --apply     # one host first
shiftmule run  playbooks/mine.yml --apply
```

Task types and examples: [playbooks.md](playbooks.md).

## 6. See what happened

```bash
shiftmule history --limit 5      # recent runs
shiftmule audit verify           # the run log has not been edited
```

Run records are kept with the project when it has a `.shiftmule/` directory.
Create one before your first `--apply` with `mkdir -m 700 .shiftmule`. Without
it, records go to `~/.local/state/shiftmule`; run these two commands from there.

## Good first habits

- Read the dry run before adding `--apply`.
- Use `--limit` to try one host before all of them.
- Treat every `delete: true` in a `sync` as dangerous: it removes files on the
  target that are missing from the source. `lint` points at each one.
- Keep playbooks in git.

## Next

| To… | Read |
| --- | --- |
| reach hosts through a jump server, or use certificates | [ssh-access.md](ssh-access.md) |
| run a playbook on a timer | [scheduling.md](scheduling.md) |
| deploy files with drift detection and rollback | [first-deploy-walkthrough.md](first-deploy-walkthrough.md) |
| check databases or hardening | [commands.md](commands.md) (`db`, `compliance`) |
| fix a problem | [troubleshooting.md](troubleshooting.md) |
