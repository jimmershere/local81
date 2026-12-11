# ShiftMule profiles

Profiles let you override base `.shiftmule/config.ini` settings per environment.

## Use a profile

```bash
shiftmule --profile prod deploy --plan .shiftmule/plans/latest.plan.json
shiftmule --profile staging doctor
```

ShiftMule loads `.shiftmule/profiles/<name>.yaml` and merges it over the base config.

## List profiles

```bash
shiftmule profiles
```

## Create a profile

```bash
shiftmule profile create prod
```

## Profile format

```yaml
shiftmule:
  profile: prod
defaults:
  rsync_opts: -aP
notifications:
  notify_on_success: true
scopes:
  web:
    target_dir: /srv/prod/app
    servers: [prod1, prod2]
```

## Notes

- Top-level maps merge with the base config.
- `scopes` entries merge by scope name.
- Profile validation is included in `shiftmule doctor`.
