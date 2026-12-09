# Learn Local-81 in ten minutes

Local-81 runs your work on other machines over plain SSH. Nothing is installed on
them. You describe the hosts once, write a playbook you can read top to bottom,
and every command shows you what it *would* do before it does anything.

Five ideas cover the whole tool:

| Idea | One line |
| --- | --- |
| **Inventory** | `inventory.yml` names each host once: address, user, how to reach it. |
| **Playbook** | A YAML list of tasks, run in order, on each host. |
| **Dry run first** | Without `--apply` nothing connects. You get the exact commands instead. |
| **ping** | Proves the route and the credentials, and explains any failure. |
| **Run record** | Every applied run is written down and chained into the audit ledger. |

## 1. Start (1 minute)

```bash
local81 start --hosts web1.example.com,web2.example.com --user deploy
```

This writes `inventory.yml` and a harmless `playbooks/hello.yml`. It never
overwrites a file that exists.

## 2. Check you can reach the hosts (1 minute)

```bash
local81 ping all
```

For each host you see the route, the key or certificate in use, and whether
passwordless `sudo` works. A failure comes with the reason and the fix — for
example *"the server refused this key: authorize it with `local81 keys copy`"*.

No key yet? `local81 keys ensure --execute`, then
`local81 keys copy --hosts web1.example.com --execute`.

## 3. Run the first playbook (2 minutes)

```bash
local81 run playbooks/hello.yml            # dry run: prints every command
local81 run playbooks/hello.yml --apply    # connects and runs
```

## 4. Write your own (5 minutes)

```yaml
name: web-release
description: Push the build and restart the app.
hosts: web                       # a host, a group, a glob, a comma list, or `all`
vars:
  release: "2026.12"
tasks:
  - name: push the build
    sync: {src: ./dist/, dest: "/srv/app/{{ release }}", exclude: [".git"]}

  - name: confirm before touching the service
    pause: {prompt: "Restart app on {{ host.name }}?"}

  - name: restart
    shell: systemctl restart app
    become: true

  - name: health check
    shell: curl -fsS http://localhost:8080/health
    register: health

  - name: report
    debug: "{{ host.name }}: {{ health.stdout }}"
```

```bash
local81 lint playbooks/web-release.yml       # catches typos before any host is touched
local81 run  playbooks/web-release.yml --limit web1 --apply    # one host first
local81 run  playbooks/web-release.yml --apply --forks 5       # then the rest, 5 at a time
```

The seven task types — `shell`, `sync`, `fetch`, `local`, `package`, `pause`,
`debug` — are described in [playbooks.md](playbooks.md).

## 5. One-off commands (30 seconds)

```bash
local81 exec web --apply -- uptime
local81 exec all --apply --become -- systemctl is-active ssh
```

## 6. Jump servers and certificates

Hosts behind a bastion, or short-lived certificates instead of scattered keys,
are two lines of inventory each. See [ssh-access.md](ssh-access.md).

## Cheat sheet

| I want to… | Command |
| --- | --- |
| see my hosts and how each is reached | `local81 hosts` |
| find out why a host is unreachable | `local81 ping HOST` |
| preview a playbook | `local81 run play.yml` |
| run it | `local81 run play.yml --apply` |
| run it on one host | `local81 run play.yml --apply --limit web1` |
| override a variable | `--var release=2026.13` |
| run without prompts (timers, CI) | `--apply --yes` |
| see past runs | `local81 history` |
| prove the run log was not edited | `local81 audit verify` |

## Coming from Ansible

| Ansible | Local-81 |
| --- | --- |
| `ansible-playbook play.yml --check` | `local81 run play.yml` (dry run is the default) |
| `ansible-playbook play.yml` | `local81 run play.yml --apply` |
| `ansible all -m ping` | `local81 ping all` (and it tells you *why* on failure) |
| `ansible web -a uptime` | `local81 exec web --apply -- uptime` |
| `--limit`, `-e k=v`, `--forks` | `--limit`, `--var k=v`, `--forks` |
| `ansible_ssh_common_args: -o ProxyJump=…` | `jump: bastion` |
| modules, roles, collections, Jinja2 | seven task types and `{{ expression }}` — on purpose |
| Python required on targets | a shell, `rsync` and `sshd` |

What Local-81 deliberately does not have: roles, handlers, loops, a module
ecosystem. If a playbook needs those, it has outgrown this tool — see
[when-to-use-local81.md](when-to-use-local81.md).
