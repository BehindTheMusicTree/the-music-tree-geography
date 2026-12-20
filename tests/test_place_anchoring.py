import pytest

from the_music_tree_geography import (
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


def graph(spans: dict[str, TimeSpan] | None = None, edges: list[PlaceEdge] | None = None, *names: str) -> PlaceGraph:
    """Open-span places named by `names` unless `spans` gives them one; `edges` are child -> parent links."""
    return PlaceGraph({**{name: TimeSpan() for name in names}, **(spans or {})}, edges or [])


def under(child: str, parent: str, span: TimeSpan | None = None) -> PlaceEdge:
    return PlaceEdge(child, parent, span or TimeSpan())


def test_chain_keeps_the_deepest_anchor_and_reports_the_others():
    places = graph(None, [under("b", "a"), under("c", "b")], "a", "b", "c")
    overviews = {"a": "oa", "b": "ob", "c": "oc"}
    assert resolve_place_anchors(places, overviews, ["a", "b", "c"]) == AnchorResolution(
        kept=(AnchorTarget("c", "oc"),),
        redundant=(RedundantAnchor("a", ("c",)), RedundantAnchor("b", ("c",))),
    )


def test_two_disjoint_anchors_are_both_kept_with_missing_overviews_as_generation_targets():
    places = graph(None, [under("x", "a"), under("y", "a")], "a", "x", "y")
    assert resolve_place_anchors(places, {"x": "ox"}, ["y", "x"]) == AnchorResolution(
        kept=(AnchorTarget("x", "ox"), AnchorTarget("y", None)),
        redundant=(),
    )


def test_dated_place_resolves_to_its_own_overview():
    places = graph(
        {"Q30386": TimeSpan(), "Q30386@1950": TimeSpan(1950, 1990)},
        [under("Q30386@1950", "Q30386")],
    )
    overview = {"Q30386@1950": "LOCAL:region-q30386-1950"}
    assert resolve_place_anchors(places, overview, ["Q30386@1950"]).kept == (
        AnchorTarget("Q30386@1950", "LOCAL:region-q30386-1950"),
    )
    dropped = resolve_place_anchors(places, overview, ["Q30386", "Q30386@1950"])
    assert dropped.kept == (AnchorTarget("Q30386@1950", "LOCAL:region-q30386-1950"),)
    assert dropped.redundant == (RedundantAnchor("Q30386", ("Q30386@1950",)),)


def test_unknown_place_ids_raise_sorted():
    with pytest.raises(UnknownPlaceError) as error:
        resolve_place_anchors(graph(None, [], "Q1"), {}, ["Qx", "Q1", "Qa"])
    assert error.value.place_ids == ("Qa", "Qx")


def test_no_anchor_resolves_to_nothing():
    assert resolve_place_anchors(graph(None, [], "Q1"), {}, []) == AnchorResolution((), ())


def test_anchors_on_disjoint_years_of_the_same_chain_are_not_redundant():
    # x covers y in 1900-1910 only; z hangs under y from 1950, so x never covers z
    places = PlaceGraph(
        {"x": TimeSpan(), "y": TimeSpan(), "z": TimeSpan()},
        [PlaceEdge("y", "x", TimeSpan(1900, 1910)), PlaceEdge("z", "y", TimeSpan(1950))],
    )
    resolution = resolve_place_anchors(places, {}, ["x", "y", "z"])
    assert resolution.kept == (AnchorTarget("x", None), AnchorTarget("z", None))
    assert resolution.redundant == (RedundantAnchor("y", ("z",)),)


def test_anchors_that_cover_each_other_in_different_years_are_both_kept():
    places = PlaceGraph(
        {"A": TimeSpan(), "B": TimeSpan()},
        [PlaceEdge("A", "B", TimeSpan(1900, 1950)), PlaceEdge("B", "A", TimeSpan(1950))],
    )
    assert resolve_place_anchors(places, {}, ["A", "B"]).kept == (AnchorTarget("A", None), AnchorTarget("B", None))


def test_a_cycle_active_in_one_year_is_rejected():
    with pytest.raises(ValueError, match="cycle"):
        PlaceGraph({"A": TimeSpan(), "B": TimeSpan()}, [under("A", "B"), under("B", "A")])


def test_historical_ancestor_within_its_span_drops_the_broader_anchor():
    places = graph(None, [under("y", "x", TimeSpan(1871, 1918))], "x", "y")
    assert resolve_place_anchors(places, {}, ["x", "y"]) == AnchorResolution(
        kept=(AnchorTarget("y", None),),
        redundant=(RedundantAnchor("x", ("y",)),),
    )


def test_open_span_diamond_keeps_the_common_descendant():
    places = graph(None, [under("b", "a"), under("c", "a"), under("d", "b"), under("d", "c")], "a", "b", "c", "d")
    assert resolve_place_anchors(places, {"d": "od"}, ["a", "d"]) == AnchorResolution(
        kept=(AnchorTarget("d", "od"),),
        redundant=(RedundantAnchor("a", ("d",)),),
    )


def test_exists_at_includes_start_and_excludes_end():
    span = TimeSpan(1900, 1910)
    assert exists_at(span, 1900)
    assert exists_at(span, 1909)
    assert not exists_at(span, 1910)
    assert not exists_at(span, 1899)
    assert exists_at(TimeSpan(), -10_000)
    assert exists_at(TimeSpan(start=1900), 3000)
    assert exists_at(TimeSpan(end=1910), 0)


@pytest.mark.parametrize(
    "build",
    [
        lambda: PlaceGraph({"a": TimeSpan()}, [PlaceEdge("a", "nope")]),
        lambda: PlaceGraph({"a": TimeSpan()}, [PlaceEdge("a", "a")]),
        lambda: PlaceGraph({"a": TimeSpan(), "b": TimeSpan(1920)}, [PlaceEdge("b", "a", TimeSpan(1900, 1910))]),
    ],
)
def test_invalid_graphs_are_rejected(build):
    with pytest.raises(ValueError):
        build()


def test_empty_time_span_is_rejected():
    with pytest.raises(ValueError):
        TimeSpan(1950, 1950)


def test_mutual_covers_do_not_drop_a_kept_descendant_of_both():
    places = PlaceGraph(
        {"A": TimeSpan(), "B": TimeSpan(), "C": TimeSpan()},
        [
            PlaceEdge("A", "B", TimeSpan(1900, 1950)),
            PlaceEdge("B", "A", TimeSpan(1950)),
            PlaceEdge("C", "A"),
        ],
    )
    assert resolve_place_anchors(places, {}, ["A", "B", "C"]) == AnchorResolution(
        kept=(AnchorTarget("C", None),),
        redundant=(RedundantAnchor("A", ("C",)), RedundantAnchor("B", ("C",))),
    )
