"""Resolution of a genre's place anchors to overviews: which anchors stand, and where each one lands.

Places form a dated graph: an edge holds for the years both its places and its own span exist, so a place can be an
ancestor of another in some years and not in others. Callers own any pseudo-root; `overview_path` gives the identifiers of generated overviews.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import inf

Bounds = tuple[float, float]
Intervals = tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class TimeSpan:
    """Years `[start, end)`; a null bound is open."""

    start: int | None = None
    end: int | None = None

    def __post_init__(self) -> None:
        if self.start is not None and self.end is not None and self.start >= self.end:
            raise ValueError(f"empty time span [{self.start}, {self.end})")

    def bounds(self) -> Bounds:
        return (-inf if self.start is None else self.start, inf if self.end is None else self.end)


def exists_at(span: TimeSpan, year: int) -> bool:
    return (span.start is None or span.start <= year) and (span.end is None or year < span.end)


@dataclass(frozen=True)
class PlaceEdge:
    """`child_id` lies under `parent_id` during `span`."""

    child_id: str
    parent_id: str
    span: TimeSpan = TimeSpan()


@dataclass(frozen=True)
class AnchorTarget:
    place_id: str
    # None: the overview of `place_id` must be generated
    overview_id: str | None


@dataclass(frozen=True)
class RedundantAnchor:
    """An anchor above other kept anchors of the same genre; `kept_place_ids` is sorted and never empty."""

    place_id: str
    kept_place_ids: tuple[str, ...]


@dataclass(frozen=True)
class AnchorResolution:
    kept: tuple[AnchorTarget, ...] = ()
    redundant: tuple[RedundantAnchor, ...] = ()


class UnknownPlaceError(ValueError):
    def __init__(self, place_ids: tuple[str, ...]) -> None:
        super().__init__(f"unknown place ids: {', '.join(place_ids)}")
        self.place_ids = place_ids


class PlaceGraph:
    """The dated place graph, indexed once and reused for every genre."""

    def __init__(self, spans: Mapping[str, TimeSpan], edges: Iterable[PlaceEdge]) -> None:
        self._bounds: dict[str, Bounds] = {place: span.bounds() for place, span in spans.items()}
        self._parents: dict[str, list[tuple[str, Intervals]]] = {}
        self._cache: dict[str, dict[str, Intervals]] = {}
        for edge in edges:
            if edge.child_id == edge.parent_id:
                raise ValueError(f"place graph self-link: {edge.child_id}")
            for place in (edge.child_id, edge.parent_id):
                if place not in self._bounds:
                    raise ValueError(
                        f"place graph edge {edge.child_id} -> {edge.parent_id} names unknown place {place}"
                    )
            effective = _intersect(
                _intersect((edge.span.bounds(),), (self._bounds[edge.child_id],)),
                (self._bounds[edge.parent_id],),
            )
            if not effective:
                raise ValueError(f"place graph edge {edge.child_id} -> {edge.parent_id} has an empty effective span")
            self._parents.setdefault(edge.child_id, []).append((edge.parent_id, effective))
        # a cycle active in some year is an error wherever it sits: walking up from every place reaches it
        for place in self._bounds:
            self._ancestors_of(place)

    def __contains__(self, place_id: object) -> bool:
        return place_id in self._bounds

    def _ancestors_of(self, place: str) -> dict[str, Intervals]:
        """Each ancestor of `place`, with the years it lies above `place`."""
        if place not in self._cache:
            self._cache[place] = self._walk_up(place)
        return self._cache[place]

    def _walk_up(self, source: str) -> dict[str, Intervals]:
        reach: dict[str, Intervals] = {}
        pending: deque[tuple[str, Intervals]] = deque([(source, (self._bounds[source],))])
        while pending:
            child, years = pending.popleft()
            for parent, link in self._parents.get(child, ()):
                carried = _intersect(years, link)
                if not carried:
                    continue
                if parent == source:
                    raise ValueError(f"place graph cycle through {source}")
                merged = _merge((*reach.get(parent, ()), *carried))
                if merged != reach.get(parent):
                    reach[parent] = merged
                    pending.append((parent, merged))
        return reach


def resolve_place_anchors(graph: PlaceGraph, overviews: Mapping[str, str], anchors: Iterable[str]) -> AnchorResolution:
    """Keeps the deepest anchors of a genre and names the redundant ones; each kept anchor targets its overview.

    `x` covers `y` when `x` is an ancestor of `y` in some year. Two anchors covering each other (in different years)
    are both kept. An anchor is redundant when it covers a kept anchor, and it then names those kept anchors.
    """
    places = sorted(set(anchors))
    unknown = tuple(place for place in places if place not in graph)
    if unknown:
        raise UnknownPlaceError(unknown)

    below: dict[str, set[str]] = {
        place: {other for other in places if other != place and place in graph._ancestors_of(other)} for place in places
    }
    # a cover that runs back through a chain of anchors (mutual, in different years) is no ancestry: drop it, so the
    # remaining relation is acyclic
    comparable = {place: {other for other in below[place] if not _reaches(below, other, place)} for place in places}

    kept: dict[str, bool] = {}

    def is_kept(place: str) -> bool:
        if place not in kept:
            kept[place] = not any(is_kept(deeper) for deeper in comparable[place])
        return kept[place]

    standing = tuple(place for place in places if is_kept(place))
    redundant = tuple(
        RedundantAnchor(place, tuple(sorted(deeper for deeper in comparable[place] if kept[deeper])))
        for place in places
        if not kept[place]
    )
    return AnchorResolution(
        kept=tuple(AnchorTarget(place, overviews.get(place)) for place in standing),
        redundant=redundant,
    )


def _reaches(relation: Mapping[str, set[str]], start: str, target: str) -> bool:
    seen: set[str] = set()
    pending = [start]
    while pending:
        for deeper in relation[pending.pop()]:
            if deeper == target:
                return True
            if deeper not in seen:
                seen.add(deeper)
                pending.append(deeper)
    return False


def _merge(bounds: Iterable[Bounds]) -> Intervals:
    merged: list[Bounds] = []
    for low, high in sorted(bounds):
        if merged and low <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], high))
        else:
            merged.append((low, high))
    return tuple(merged)


def _intersect(left: Intervals, right: Intervals) -> Intervals:
    return _merge(
        (max(a_low, b_low), min(a_high, b_high))
        for a_low, a_high in left
        for b_low, b_high in right
        if max(a_low, b_low) < min(a_high, b_high)
    )
