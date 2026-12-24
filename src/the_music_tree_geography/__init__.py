"""Geographic contracts independent of music classification and persistence."""

from .contracts import ReferenceGeometry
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
    "PlaceEdge",
    "PlaceGraph",
    "PlaceHierarchy",
    "PlannedOverview",
    "RedundantAnchor",
    "ReferenceGeometry",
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
