# experiments/

Experiment definitions and run records. Every experiment must record:
identifier, agent id, parent generation, config, seed, dataset version,
environment version, metrics and result (see Rule 4 in `docs/ARCHITECTURE.md`).
MLflow tracking is opt-in (`RUDRA_MLFLOW_ENABLED`); experiments recorded
there are never auto-registered as production models.
