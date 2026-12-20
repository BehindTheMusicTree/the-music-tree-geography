"""Geographic contracts independent of music classification and persistence."""

from .contracts import Decision, Extent, PlaceStatement, ReferenceGeometry, RelationDecision, SpatialEvidence
from .place_anchoring import (
    AnchorResolution,
    AnchorTarget,
    PlaceEdge,
    PlaceGraph,
    RedundantAnchor,
    TimeSpan,
    UnknownPlaceError,
    exists_at,
    resolve_place_anchors,
)

__all__ = [
    "AnchorResolution",
    "AnchorTarget",
    "Decision",
    "Extent",
    "PlaceEdge",
    "PlaceGraph",
    "PlaceStatement",
    "ReferenceGeometry",
    "RedundantAnchor",
    "RelationDecision",
    "SpatialEvidence",
    "TimeSpan",
    "UnknownPlaceError",
    "exists_at",
    "resolve_place_anchors",
]
