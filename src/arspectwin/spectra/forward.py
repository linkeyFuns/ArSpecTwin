"""Compatibility exports for the original spectral forward entry point."""

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from arspectwin.forward import (
        ForwardConservationAudit as ForwardConservationAudit,
    )
    from arspectwin.forward import (
        ForwardResult as ForwardResult,
    )
    from arspectwin.forward import (
        forward_spectrum as forward_spectrum,
    )

__all__ = ["ForwardConservationAudit", "ForwardResult", "forward_spectrum"]


def __getattr__(name: str) -> object:
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from arspectwin import forward

    return cast(object, getattr(forward, name))


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
