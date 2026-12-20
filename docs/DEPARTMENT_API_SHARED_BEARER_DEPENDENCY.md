# Department API Shared Bearer Dependency

The route-level dependency is now stored once as `worker_credentials = Depends(bearer)` and reused as the default on each endpoint. The internal `principal` helper receives credentials as an ordinary argument. This avoids FastAPI's incorrect `query.sent` inference while satisfying Ruff B008 without suppressions.
