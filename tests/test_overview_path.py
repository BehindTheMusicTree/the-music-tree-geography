import pytest

from the_music_tree_geography import (
    PlaceHierarchy,
    PlannedOverview,
    UnknownPlaceError,
    missing_places,
    overview_id,
    overview_parents,
    plan_overviews,
)

ROOT = "Q205049"
# nested zones Q10 > Q11 > country Q12 > unit Q13 > city Q14
NESTED = PlaceHierarchy({"Q11": ("Q10",), "Q12": ("Q11",), "Q13": ("Q12",), "Q14": ("Q13",)})


def planned(place: str, *parents: str) -> PlannedOverview:
    qid = place.lower()
    return PlannedOverview(place, f"LOCAL:region-{qid}", f"music of L{place[1:]}", parents)


def labels(*places: str) -> dict[str, str]:
    return {place: f"L{place[1:]}" for place in places}


@pytest.mark.parametrize(
    ("hierarchy", "overviews", "anchor", "expected"),
    [
        pytest.param(
            NESTED,
            {"Q10": "Q900"},
            "Q14",
            (
                planned("Q11", "Q900"),
                planned("Q12", "LOCAL:region-q11"),
                planned("Q13", "LOCAL:region-q12"),
                planned("Q14", "LOCAL:region-q13"),
            ),
            id="nested-zones",
        ),
        pytest.param(
            NESTED,
            {"Q10": "Q900", "Q11": "LOCAL:region-q11", "Q12": "LOCAL:region-q12"},
            "Q14",
            (planned("Q13", "LOCAL:region-q12"), planned("Q14", "LOCAL:region-q13")),
            id="partial-path",
        ),
        pytest.param(
            PlaceHierarchy({"Q22": ("Q20", "Q21"), "Q23": ("Q22",)}),
            {"Q20": "Q920", "Q21": "Q921"},
            "Q23",
            (planned("Q22", "Q920", "Q921"), planned("Q23", "LOCAL:region-q22")),
            id="shared-parents",
        ),
        pytest.param(
            PlaceHierarchy({"Q31": ("Q30",)}),
            {},
            "Q31",
            (planned("Q30", ROOT), planned("Q31", "LOCAL:region-q30")),
            id="no-ancestor-overview",
        ),
        pytest.param(PlaceHierarchy({}), {"Q40": "Q940"}, "Q40", (), id="existing-overview"),
    ],
)
def test_plan_overviews(hierarchy, overviews, anchor, expected):
    places = {anchor, *hierarchy.ancestors(anchor)}

    assert plan_overviews(hierarchy, overviews, labels(*places), [anchor], ROOT) == expected


def test_plan_does_not_depend_on_input_order():
    hierarchy = PlaceHierarchy({"Q3": ("Q2", "Q1"), "Q4": ("Q1",)})
    reversed_hierarchy = PlaceHierarchy({"Q4": ("Q1",), "Q3": ("Q1", "Q2")})
    names = labels("Q1", "Q2", "Q3", "Q4")

    plan = plan_overviews(hierarchy, {}, names, ["Q4", "Q3"], ROOT)

    assert [target.place_id for target in plan] == ["Q1", "Q2", "Q3", "Q4"]
    assert plan == plan_overviews(reversed_hierarchy, {}, names, ["Q3", "Q4", "Q3"], ROOT)


def test_two_places_sharing_an_overview_give_it_once():
    hierarchy = PlaceHierarchy({"Q3": ("Q1", "Q2")})

    assert overview_parents(hierarchy, {"Q1": "Q900", "Q2": "Q900"}, "Q3", ROOT) == ("Q900",)


def test_without_a_root_a_top_place_has_no_parent():
    assert plan_overviews(PlaceHierarchy({}), {}, labels("Q1"), ["Q1"], None) == (planned("Q1"),)


@pytest.mark.parametrize(
    ("place", "known", "unknown"),
    [
        pytest.param("Q9", (), ("Q9",), id="requested"),
        pytest.param("Q2", ("Q2",), ("Q1",), id="to-create"),
    ],
)
def test_unknown_places_raise(place, known, unknown):
    with pytest.raises(UnknownPlaceError) as raised:
        plan_overviews(PlaceHierarchy({"Q2": ("Q1",)}), {}, labels(*known), [place], ROOT)

    assert raised.value.place_ids == unknown


@pytest.mark.parametrize(
    ("overviews", "places", "taken"),
    [
        pytest.param({"Q2": "LOCAL:region-q1"}, ["Q1"], "LOCAL:region-q1", id="existing"),
        pytest.param({}, ["a-b", "a_b"], "LOCAL:region-a-b", id="created"),
        pytest.param({}, ["world"], "LOCAL:region-world", id="root"),
    ],
)
def test_taken_overview_id_raises(overviews, places, taken):
    with pytest.raises(ValueError, match=f"^overview id already taken: {taken} for place "):
        plan_overviews(
            PlaceHierarchy({}), overviews, {place: place for place in ["Q2", *places]}, places, "LOCAL:region-world"
        )


def test_requested_place_with_an_overview_must_still_be_known():
    with pytest.raises(UnknownPlaceError):
        plan_overviews(PlaceHierarchy({}), {"Q1": "Q900"}, {}, ["Q1"], ROOT)


def test_missing_places_include_uncovered_ancestors():
    assert missing_places(NESTED, {"Q10", "Q12"}, ["Q13"]) == {"Q11", "Q13"}


def test_most_specific_drops_ancestors():
    assert NESTED.most_specific({"Q10", "Q12", "Q14"}) == {"Q14"}


@pytest.mark.parametrize(
    ("parents", "cycle"),
    [
        ({"a": ("a",)}, "a -> a"),
        ({"a": ("b",), "b": ("a",)}, "a -> b -> a"),
        ({"a": ("b",), "b": ("c",), "c": ("b",)}, "b -> c -> b"),
    ],
)
def test_cycle_is_rejected(parents, cycle):
    with pytest.raises(ValueError, match=f"^place hierarchy cycle: {cycle}$"):
        PlaceHierarchy(parents)


def test_long_chain_is_accepted():
    PlaceHierarchy({str(i): (str(i + 1),) for i in range(5000)})


@pytest.mark.parametrize(
    ("place", "expected"),
    [
        ("Q12736", "q12736"),
        ("ne:14", "ne-14"),
        ("Q33946@1918", "q33946-1918"),
        ("Q33946@-500", "q33946-bc500"),
        ("a_b", "a-b"),
    ],
)
def test_overview_id(place, expected):
    assert overview_id(place) == f"LOCAL:region-{expected}"
