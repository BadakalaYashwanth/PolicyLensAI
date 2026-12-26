"""PolicyLens AI MCP server (Step 11).

Exposes existing PolicyLens backend capabilities (policy retrieval,
report metadata/generation) as Model Context Protocol tools for
authorized AI clients. This package contains **no business logic of
its own**: every tool delegates to the existing application services
(`app.services.*`, `app.services.reporting.*`) and the shared
database session configuration.

Transport: Streamable HTTP (default) with Bearer-JWT authentication
validated in the surrounding ASGI layer; stdio available for local
development. Identity is always derived from the validated token —
never from tool arguments.
"""
