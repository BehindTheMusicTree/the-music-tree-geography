"""Geographic contracts independent of music classification and persistence."""

from .contracts import Decision, Extent, PlaceStatement, ReferenceGeometry, RelationDecision, SpatialEvidence
from .overview_path import (
    ID_PREFIX,
    PlaceHierarchy,
    PlannedOverview,
    missing_places,
    overview_id,
    overview_name,
    overview_parents,
    plan_overviews,
)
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
    "ID_PREFIX",
    "AnchorResolution",
    "AnchorTarget",
    "Decision",
    "Extent",
    "PlaceEdge",
    "PlaceGraph",
    "PlaceHierarchy",
    "PlaceStatement",
    "PlannedOverview",
    "RedundantAnchor",
    "ReferenceGeometry",
    "RelationDecision",
    "SpatialEvidence",
    "TimeSpan",
    "UnknownPlaceError",
    "exists_at",
    "missing_places",
    "overview_id",
    "overview_name",
    "overview_parents",
    "plan_overviews",
    "resolve_place_anchors",
]
