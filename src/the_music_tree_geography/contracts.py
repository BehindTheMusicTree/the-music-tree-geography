"""Geographic records; no processing dependencies required."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class ReferenceGeometry:
    geometry: BaseGeometry
    complete: bool
    source: str
    boundary_kind: Literal["independent", "point", "succession", "display"]
    derived_from: frozenset[tuple[str, str]] = frozenset()
    start_year: int | None = None
    end_year: int | None = None
    uncertainty_m: float = 0
