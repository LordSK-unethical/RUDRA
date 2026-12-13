# config/

YAML configuration layers. `base.yaml` holds safe defaults; `development.yaml`
and `testing.yaml` are example profiles. Actual selection: `RUDRA_CONFIG_FILE`
env var, else `config/base.yaml` if present, else built-in defaults.
Environment variables (`RUDRA_*`) always override YAML. See
`src/rudra/core/config.py` and `docs/DEVELOPMENT_SETUP.md`.
No secrets belong in these files.
