# Department API Dependency Compatibility Fix

The previous CI diagnostic identified FastAPI treating the `sent` parameter as a required query parameter (`loc=['query','sent']`). The router now uses the explicit `sent: ... = Depends(bearer)` form on the helper and route handlers instead of the `Annotated` dependency form. This commit requests a fresh compatibility test against the pinned current FastAPI resolver.
