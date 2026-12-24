"""Overviews of places: their identifiers, their parents, and the ones missing above a place.

A place hierarchy is the undated DAG of immediate parents. Unlike `place_anchoring`, nothing here depends on time.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Set
from dataclasses import dataclass, field

from .place_anchoring import UnknownPlaceError

ID_PREFIX = "LOCAL:region-"


def overview_id(place_id: str) -> str:
    return ID_PREFIX + place_id.lower().replace("@-", "-bc").replace("@", "-").replace(":", "-").replace("_", "-")


def overview_name(label: str) -> str:
    return f"music of {label}"


@dataclass(frozen=True)
class PlaceHierarchy:
    """Immediate parents of each place. A place without an entry has none; a cycle raises `ValueError`."""

    parents: Mapping[str, tuple[str, ...]]
    _ancestors: dict[str, frozenset[str]] = field(default_factory=dict, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Iterative, so a long chain cannot exhaust the recursion limit before it is rejected.
        done: set[str] = set()
        for start in sorted(self.parents):
            if start in done:
                continue
            path = {start: None}
            pending = [iter(self.parents[start])]
            while pending:
                parent = next(pending[-1], None)
                if parent is None:
                    pending.pop()
                    done.add(path.popitem()[0])
                elif parent in path:
                    chain = list(path)
                    cycle = [*chain[chain.index(parent) :], parent]
                    raise ValueError(f"place hierarchy cycle: {' -> '.join(cycle)}")
                elif parent not in done:
                    path[parent] = None
                    pending.append(iter(self.parents.get(parent, ())))

    def ancestors(self, place: str) -> frozenset[str]:
        if place not in self._ancestors:
            parents = self.parents.get(place, ())
            self._ancestors[place] = frozenset(parents).union(*(self.ancestors(p) for p in parents))
        return self._ancestors[place]

    def most_specific(self, places: Set[str]) -> set[str]:
        return set(places) - set().union(*(self.ancestors(p) for p in places))

    def nearest_holders(self, place: str, holders: Set[str]) -> tuple[str, ...]:
        found, seen = set(), set()
        pending = list(self.parents.get(place, ()))
        while pending:
            parent = pending.pop()
            if parent not in seen:
                seen.add(parent)
                if parent in holders:
                    found.add(parent)
                else:
                    pending.extend(self.parents.get(parent, ()))
        return tuple(sorted(self.most_specific(found)))


def missing_places(hierarchy: PlaceHierarchy, covered: Set[str], places: Iterable[str]) -> frozenset[str]:
    """The places and all their ancestors, minus the covered ones."""
    needed = set(places)
    return frozenset(needed.union(*(hierarchy.ancestors(p) for p in needed)) - covered)


def overview_parents(
    hierarchy: PlaceHierarchy,
    overviews: Mapping[str, str],
    place: str,
    root_overview_id: str | None,
) -> tuple[str, ...]:
    """Overviews of the nearest ancestors that have one, else the root, or nothing when there is no root."""
    holders = hierarchy.nearest_holders(place, overviews.keys())
    if holders:
        return tuple(dict.fromkeys(overviews[holder] for holder in holders))
    return () if root_overview_id is None else (root_overview_id,)


@dataclass(frozen=True)
class PlannedOverview:
    place_id: str
    overview_id: str
    name: str
    parent_overview_ids: tuple[str, ...]


def plan_overviews(
    hierarchy: PlaceHierarchy,
    overviews: Mapping[str, str],
    labels: Mapping[str, str],
    places: Iterable[str],
    root_overview_id: str | None,
) -> tuple[PlannedOverview, ...]:
    """The overviews to create for the places and the path above them, sorted by place ID.

    `overviews` maps each place to its existing overview, whose ID may differ from `overview_id(place)`. `labels` names
    every known place; a requested place or a place to create missing from it raises `UnknownPlaceError`. A created ID
    already held by the root, an existing overview or another created one raises `ValueError`.

    Precondition: every ancestor of an existing overview has an overview. Existing overviews are never moved under a
    created one. Curated prohibitions are ignored: the caller removes prohibited parents.
    """
    requested = set(places)
    missing = missing_places(hierarchy, overviews.keys(), requested)
    unknown = (requested | missing) - labels.keys()
    if unknown:
        raise UnknownPlaceError(tuple(sorted(unknown)))
    created: dict[str, str] = {}
    taken = set(overviews.values())
    if root_overview_id is not None:
        taken.add(root_overview_id)
    for place in sorted(missing):
        created[place] = overview_id(place)
        if created[place] in taken:
            raise ValueError(f"overview id already taken: {created[place]} for place {place}")
        taken.add(created[place])
    all_overviews = {**overviews, **created}
    return tuple(
        PlannedOverview(
            place_id=place,
            overview_id=created[place],
            name=overview_name(labels[place]),
            parent_overview_ids=overview_parents(hierarchy, all_overviews, place, root_overview_id),
        )
        for place in sorted(missing)
    )
