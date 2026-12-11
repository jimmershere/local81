# SSH access: keys, jump servers and certificates

ShiftMule uses your own `ssh` and `rsync`. The inventory adds only the flags each
host needs, so anything already in `~/.ssh/config` keeps working.

There are three setups, in order of effort. Pick the simplest one that fits.

| Setup | Good for | Cost |
| --- | --- | --- |
| **1. A key** | a handful of hosts you reach directly | copy one public key to each host |
| **2. A key through a jump server** | hosts on a private network | one more line of inventory |
| **3. Certificates** | more than a few hosts or operators; access that should expire | a CA, trusted once per host |

## The inventory

```yaml
# inventory.yml
defaults:
  user: deploy
  identity: ~/.ssh/id_ed25519
hosts:
  web1: {address: 10.0.0.11, groups: [web]}
  web2: {address: 10.0.0.12, groups: [web]}
  db1:  {address: 10.0.0.21, user: postgres, port: 2222}
```

Found in this order: `--inventory PATH`, `$SHIFTMULE_INVENTORY`, `./inventory.yml`,
`./.shiftmule/inventory.yml`, `~/.config/shiftmule/inventory.yml`.

Host keys: `address` (defaults to the name), `user`, `port`, `jump`, `identity`,
`certificate`, `host_key_checking`, `groups`, `vars`. Anything under `defaults:`
applies to every host that does not override it. Unknown keys are errors.

`shiftmule hosts` prints the inventory and each host's route. `shiftmule ping all`
proves it.

## 1. A key

```bash
shiftmule keys ensure --execute                       # make an ed25519 key if you have none
shiftmule keys copy --hosts web1,web2 --execute       # authorize it (asks each host's password once)
shiftmule ping all
```

## 2. Through a jump server

Name the jump once. Every host goes through it; the jump itself is reached directly.

```yaml
defaults:
  user: deploy
  identity: ~/.ssh/id_ed25519
  jump: bastion
hosts:
  bastion: {address: bastion.example.com, jump: none}
  web1:    {address: 10.0.0.11}
  web2:    {address: 10.0.0.12}
```

- `jump:` is an inventory host name, or a literal `[user@]host[:port]`.
- A jump may itself have a `jump:` (up to four hops; loops are detected).
- `jump: none` on a host opts it out of the default.
- Your key never leaves the control node — the jump only relays the connection,
  so there is no agent forwarding and nothing to steal from the bastion.

`shiftmule start --hosts web1,web2 --jump ops@bastion.example.com` writes this for you.

**Why not `ssh -J`?** The connection `-J` opens to the jump does not inherit
`-i` or `CertificateFile` from the command line, so a key named only in the
inventory would silently not be offered to the jump. ShiftMule writes the hop as
an explicit `ProxyCommand` that carries the jump's own options. The dry run
shows it in full.

## 3. Certificates

With plain keys, every host holds a copy of every operator's public key, and
removing someone means editing `authorized_keys` everywhere. With certificates,
each host trusts **one** CA key. An operator's key works only while its
certificate is valid, and the certificate expires by itself.

Run the CA on the control node or the jump server.

```bash
shiftmule ca init --execute                 # 1. create the CA (asks for a passphrase)
shiftmule ca trust all --execute            # 2. hosts trust the CA
shiftmule ca sign --execute                 # 3. certify your key for 16 hours
shiftmule ping all                          # 4. prove it
```

Then tell the inventory to use it:

```yaml
defaults:
  identity: ~/.ssh/id_ed25519
  certificate: ~/.ssh/id_ed25519-cert.pub
```

What each step does:

- **`ca init`** writes `~/.config/shiftmule/ca/shiftmule_user_ca` (mode 0600). Give
  it a passphrase: whoever can use this key can mint access to every host that
  trusts it. `--no-passphrase` exists for automation and says so loudly.
- **`ca trust PATTERN`** installs the CA *public* key as
  `/etc/ssh/shiftmule_user_ca.pub` and a drop-in
  `/etc/ssh/sshd_config.d/50-shiftmule-user-ca.conf`, runs `sshd -t`, and reloads
  sshd only if the config is valid — otherwise it removes the drop-in and
  reloads nothing. It then checks that sshd really reports the CA as trusted. It
  needs passwordless sudo. **It does not touch `authorized_keys`**, so key login
  keeps working as the fallback until you remove those entries yourself.
- **`ca sign`** issues `<key>-cert.pub` beside the public key.
  - `--validity` — default `+16h`, a working day. `+1h` for a single change,
    `+52w` for an unattended timer.
  - `--principals` — the login users the certificate may be. Default: every
    `user` in the inventory. A certificate for `deploy` cannot log in as `root`.
  - `--id` — written to the host's auth log on every login, so logs show *who*.
- **`ca status`** shows the CA fingerprint and whether your certificate is still
  valid.

Renewing is step 3 again. Onboarding a new operator is one `ca sign` with their
public key — no host is touched. To stop trusting the CA on a host, delete the
drop-in and reload sshd.

Everything is planned unless `--execute` is given.

### What certificates do not do here

- **Host certificates** (so operators never see a host-key prompt) are not
  managed; host keys are still pinned in `known_hosts`.
- **Revocation lists** are not managed. Use short validity instead: an unrenewed
  16-hour certificate is revoked by tomorrow.
- `ca trust` supports hosts whose `sshd_config` includes
  `/etc/ssh/sshd_config.d/` (Debian, Ubuntu, RHEL 9+). On others it stops and
  tells you the one line to add by hand.

## Host-key checking

Strict by default (`StrictHostKeyChecking=yes`): trust-on-first-use on an
untrusted network is exactly when an impostor gets accepted. To enrol a new host
on a network you trust, either pin its key yourself or set
`host_key_checking: accept-new` on that host (or export `SHIFTMULE_SSH_INSECURE=1` for
one command). `CheckHostIP=no` is always set, so a host that changes DHCP lease
is not mistaken for an attack.

## When it does not connect

`shiftmule ping HOST` prints the route, the credentials, the last line ssh said,
a suggested fix, and the exact `ssh` command to try by hand.
