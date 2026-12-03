"""FastAPI backend wrapping the ArSpecTwin computation library.

The backend is a thin REST adapter over ``src/arspectwin``: it does not reimplement
physics, numerics, or the hash/identity/receipt machinery. All science stays in the
core library.
"""
