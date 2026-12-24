import pytest
import polars as pl

from the_music_tree_geography.entity_succession import resolve_succession
from the_music_tree_geography.entity_time_span import resolve_time_spans

CLAIM_SCHEMA = {"item_id": pl.String, "property": pl.String, "value": pl.String, "time_precision": pl.Int8}
OVERRIDE_SCHEMA = {
    "entity_id": pl.String,
    "start_year": pl.Int32,
    "end_year": pl.Int32,
    "is_open_start": pl.Boolean,
    "is_open_ended": pl.Boolean,
}
QUALIFIER_SCHEMA = {
    "item_id": pl.String,
    "statement_id": pl.String,
    "rank": pl.String,
    "qualifier_property": pl.String,
    "value": pl.String,
    "time_precision": pl.Int8,
}
CLIOPATRIA_SCHEMA = {"wikidata_id": pl.String, "from_year": pl.Int32, "to_year": pl.Int32}


def test_succession_preserves_identity_and_both_sources_without_self_or_unknown_edges():
    claims = pl.DataFrame(
        {
            "item_id": ["Q2", "Q1", "Q3", "Q3"],
            "property": ["P1365", "P1366", "P1365", "P1366"],
            "value": ["Q1", "Q2", "Q3", "Q99"],
        }
    )
    crosswalk = pl.DataFrame({"entity_id": ["place:1", "place:2", "place:3"], "wikidata_id": ["Q1", "Q2", "Q3"]})
    assert resolve_succession(claims, crosswalk).rows() == [("place:1", "place:2", "P1365,P1366")]
    assert resolve_succession(claims.clear(), crosswalk).is_empty()


def test_temporal_priorities_provenance_unknowns_and_curated_overrides():
    claims = pl.DataFrame(
        [
            ("Q1", "P571", "-3500-01-01T00:00:00Z", 7),
            ("Q1", "P580", "-4000-01-01T00:00:00Z", 9),
            ("Q1", "P576", "-1800-01-01T00:00:00Z", 7),
            ("Q2", "P2348", "Q20", None),
            ("Q20", "P580", "+0500-01-01T00:00:00Z", 8),
            ("Q20", "P582", "+0700-01-01T00:00:00Z", 8),
            ("Q3", "P580", "-2500000000-01-01T00:00:00Z", 1),
        ],
        schema={"item_id": pl.String, "property": pl.String, "value": pl.String, "time_precision": pl.Int8},
        orient="row",
    )
    entities = pl.DataFrame({"entity_id": ["Q1", "Q2", "Q3", "lang1"]})
    crosswalk = pl.DataFrame({"entity_id": ["Q1", "Q2", "Q3", "lang1"], "wikidata_id": ["Q1", "Q2", "Q3", "Q4"]})
    languoids = pl.DataFrame(
        {"glottocode": ["lang1"], "first_year_of_documentation": [1800], "last_year_of_documentation": [1900]}
    )
    overrides = pl.DataFrame(
        {
            "entity_id": ["Q1"],
            "start_year": [None],
            "end_year": [-1700],
            "is_open_ended": [False],
            "is_open_start": [False],
        }
    )
    rows = {
        row["entity_id"]: row
        for row in resolve_time_spans(
            languoids,
            claims,
            entities,
            crosswalk,
            overrides,
            neighbour_claims=pl.DataFrame(schema=CLAIM_SCHEMA),
            instance_qualifiers=pl.DataFrame(schema=QUALIFIER_SCHEMA),
            cliopatria=pl.DataFrame(schema=CLIOPATRIA_SCHEMA),
            current_entity_ids=frozenset(),
            polity_entity_ids=frozenset(),
        ).to_dicts()
    }
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"], rows["Q1"]["start_precision"]) == (-3500, "P571", 7)
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"], rows["Q1"]["end_precision"]) == (-1700, "curation", None)
    assert (rows["Q2"]["start_year"], rows["Q2"]["end_year"], rows["Q2"]["start_source"]) == (500, 700, "period")
    assert rows["Q3"]["start_year"] is None
    assert rows["Q3"]["end_year"] is None
    assert (rows["lang1"]["start_year"], rows["lang1"]["end_source"]) == (1800, "glottolog")


def _resolve(
    claims,
    entities,
    *,
    neighbour_claims=(),
    instance_qualifiers=(),
    cliopatria=(),
    overrides=None,
    current=(),
    polity=None,
    crosswalk=None,
):
    ids = [entity for entity in entities]
    return {
        row["entity_id"]: row
        for row in resolve_time_spans(
            pl.DataFrame(
                schema={
                    "glottocode": pl.String,
                    "first_year_of_documentation": pl.Int32,
                    "last_year_of_documentation": pl.Int32,
                }
            ),
            pl.DataFrame(claims, schema=CLAIM_SCHEMA, orient="row"),
            pl.DataFrame({"entity_id": ids}),
            pl.DataFrame(
                crosswalk if crosswalk is not None else [(entity, entity) for entity in ids],
                schema=["entity_id", "wikidata_id"],
                orient="row",
            ),
            overrides if overrides is not None else pl.DataFrame(schema=OVERRIDE_SCHEMA),
            neighbour_claims=pl.DataFrame(neighbour_claims, schema=CLAIM_SCHEMA, orient="row"),
            instance_qualifiers=pl.DataFrame(instance_qualifiers, schema=QUALIFIER_SCHEMA, orient="row"),
            cliopatria=pl.DataFrame(cliopatria, schema=CLIOPATRIA_SCHEMA, orient="row"),
            current_entity_ids=frozenset(current),
            polity_entity_ids=frozenset(ids if polity is None else polity),
        ).to_dicts()
    }


def test_instance_qualifier_dates_only_the_end_and_ignores_deprecated_ranks():
    rows = _resolve(
        [],
        ["Q1", "Q2"],
        instance_qualifiers=[
            ("Q1", "s1", "normal", "P582", "+1975-01-01T00:00:00Z", 9),
            ("Q1", "s2", "normal", "P580", "+1900-01-01T00:00:00Z", 9),
            ("Q2", "s3", "deprecated", "P582", "+1800-01-01T00:00:00Z", 9),
        ],
    )
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"], rows["Q1"]["end_precision"]) == (
        1975,
        "instance_qualifier",
        9,
    )
    assert rows["Q1"]["start_year"] is None
    assert rows["Q2"]["end_year"] is None


def test_succession_uses_own_dates_of_in_set_and_outside_neighbours_and_never_chains():
    rows = _resolve(
        [
            ("Q1", "P576", "+1800-01-01T00:00:00Z", 9),
            ("Q2", "P1365", "Q1", None),
            ("Q2", "P1366", "Q9", None),
            ("Q3", "P1365", "Q4", None),
            ("Q4", "P2348", "Q40", None),
            ("Q40", "P580", "+1000-01-01T00:00:00Z", 9),
            ("Q5", "P1365", "Q2", None),
        ],
        ["Q1", "Q2", "Q3", "Q4", "Q5"],
        neighbour_claims=[("Q9", "P580", "+1900-01-01T00:00:00Z", 9)],
    )
    assert (rows["Q2"]["start_year"], rows["Q2"]["start_source"], rows["Q2"]["start_precision"]) == (
        1800,
        "succession",
        9,
    )
    assert (rows["Q2"]["end_year"], rows["Q2"]["end_source"]) == (1900, "succession")
    assert rows["Q3"]["start_year"] is None  # Q4 is dated by period only, which a neighbour does not lend
    assert rows["Q5"]["start_year"] is None  # Q2's succession-derived dates are not chained


def test_cliopatria_is_the_last_sourced_fallback_and_curation_still_wins():
    rows = _resolve(
        [
            ("Q1", "P571", "+1500-01-01T00:00:00Z", 9),
            ("Q3", "P1365", "Q4", None),
            ("Q4", "P576", "+1700-01-01T00:00:00Z", 9),
        ],
        ["Q1", "Q2", "Q3"],
        cliopatria=[("Q1", 1400, 1600), ("Q2", 1200, None), ("Q3", 1000, 1800)],
        overrides=pl.DataFrame(
            {
                "entity_id": ["Q2"],
                "start_year": [1250],
                "end_year": [None],
                "is_open_ended": [False],
                "is_open_start": [False],
            },
            schema=OVERRIDE_SCHEMA,
        ),
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (1500, "P571")
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"], rows["Q1"]["end_precision"]) == (1600, "cliopatria", None)
    assert (rows["Q2"]["start_year"], rows["Q2"]["start_source"]) == (1250, "curation")
    assert rows["Q2"]["end_year"] is None
    assert (rows["Q3"]["start_year"], rows["Q3"]["start_source"]) == (1700, "succession")
    assert (rows["Q3"]["end_year"], rows["Q3"]["end_source"]) == (1800, "cliopatria")


def test_cliopatria_dates_only_polity_entities():
    rows = _resolve(
        [],
        ["Q1", "Q2"],
        cliopatria=[("Q1", 1830, 1833), ("Q2", 1400, 1600)],
        polity=["Q2"],
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (None, None)
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"]) == (None, None)
    assert (rows["Q2"]["start_year"], rows["Q2"]["start_source"]) == (1400, "cliopatria")
    assert (rows["Q2"]["end_year"], rows["Q2"]["end_source"]) == (1600, "cliopatria")


def test_cliopatria_dates_only_the_polity_that_shares_a_wikidata_id():
    rows = _resolve(
        [],
        ["Q1", "Q2"],
        cliopatria=[("Q1", 1400, 1600)],
        polity=["Q2"],
        crosswalk=[("Q1", "Q1"), ("Q2", "Q1")],
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["end_year"]) == (None, None)
    assert (rows["Q2"]["start_year"], rows["Q2"]["end_year"]) == (1400, 1600)


def test_new_sources_rank_below_existing_ones_and_ignore_self_edges_and_null_ranks():
    rows = _resolve(
        [
            ("Q1", "P582", "+1900-01-01T00:00:00Z", 9),
            ("Q2", "P2348", "Q20", None),
            ("Q20", "P580", "+0500-01-01T00:00:00Z", 8),
            ("Q3", "P576", "+1800-01-01T00:00:00Z", 9),
            ("Q3", "P1365", "Q3", None),
            ("Q5", "P1365", "Q6", None),
            ("Q5", "P1365", "Q7", None),
            ("Q6", "P576", "+1900-01-01T00:00:00Z", 9),
            ("Q7", "P576", "+1950-01-01T00:00:00Z", 9),
        ],
        ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"],
        instance_qualifiers=[
            ("Q1", "s1", "normal", "P582", "+1800-01-01T00:00:00Z", 9),
            ("Q4", "s2", None, "P582", "+1700-01-01T00:00:00Z", 9),
        ],
        cliopatria=[("Q2", 100, 800)],
    )
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"]) == (1900, "P582")
    assert (rows["Q2"]["start_year"], rows["Q2"]["start_source"]) == (500, "period")
    assert (rows["Q2"]["end_year"], rows["Q2"]["end_source"]) == (800, "cliopatria")
    assert rows["Q3"]["start_year"] is None
    assert (rows["Q4"]["end_year"], rows["Q4"]["end_source"]) == (1700, "instance_qualifier")
    assert (rows["Q5"]["start_year"], rows["Q5"]["start_source"]) == (1900, "succession")


def test_current_entities_drop_inferred_ends_but_keep_own_dates_and_curation():
    rows = _resolve(
        [
            ("Q1", "P571", "+1500-01-01T00:00:00Z", 9),
            ("Q1", "P1366", "Q9", None),
            ("Q9", "P580", "+1784-01-01T00:00:00Z", 9),
            ("Q2", "P576", "+2015-01-01T00:00:00Z", 9),
            ("Q3", "P571", "+1500-01-01T00:00:00Z", 9),
            ("Q5", "P1366", "Q9", None),
        ],
        ["Q1", "Q2", "Q3", "Q4", "Q5"],
        instance_qualifiers=[("Q1", "s1", "normal", "P582", "+1960-01-01T00:00:00Z", 9)],
        cliopatria=[("Q1", 1400, 1931), ("Q2", 1000, 1100), ("Q3", 1400, 1700), ("Q4", 1200, 1300)],
        overrides=pl.DataFrame(
            {
                "entity_id": ["Q3"],
                "start_year": [None],
                "end_year": [1800],
                "is_open_ended": [False],
                "is_open_start": [False],
            },
            schema=OVERRIDE_SCHEMA,
        ),
        current=["Q1", "Q2", "Q3", "Q5"],
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (1500, "P571")
    assert rows["Q1"]["end_year"] is None
    assert (rows["Q2"]["end_year"], rows["Q2"]["end_source"]) == (2015, "P576")
    assert (rows["Q3"]["end_year"], rows["Q3"]["end_source"]) == (1800, "curation")
    assert (rows["Q4"]["end_year"], rows["Q4"]["end_source"]) == (1300, "cliopatria")
    assert rows["Q5"]["end_year"] is None


def test_inverted_spans_drop_the_weaker_bound_and_fall_back_to_the_next_candidate():
    rows = _resolve(
        [
            # United Republic of Cameroon (pipelines#646): its successor Cameroon was founded in 1960
            ("Q1", "P571", "+1972-05-20T00:00:00Z", 11),
            ("Q1", "P1366", "Q9", None),
            ("Q9", "P571", "+1960-01-01T00:00:00Z", 11),
            ("Q2", "P571", "+1900-01-01T00:00:00Z", 9),
            ("Q2", "P1366", "Q9", None),
            ("Q3", "P571", "+1000-01-01T00:00:00Z", 9),
            ("Q3", "P576", "+970-01-01T00:00:00Z", 9),
            ("Q4", "P1365", "Q8", None),
            ("Q8", "P576", "+1900-01-01T00:00:00Z", 9),
            ("Q4", "P576", "+1850-01-01T00:00:00Z", 9),
        ],
        ["Q1", "Q2", "Q3", "Q4"],
        cliopatria=[("Q1", 1972, 1984), ("Q3", 900, 1100)],
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (1972, "P571")
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"]) == (1984, "cliopatria")
    assert (rows["Q2"]["start_year"], rows["Q2"]["end_year"]) == (1900, 1960)
    assert (rows["Q3"]["start_year"], rows["Q3"]["start_source"]) == (900, "cliopatria")
    assert (rows["Q3"]["end_year"], rows["Q3"]["end_source"]) == (1100, "cliopatria")
    assert (rows["Q4"]["start_year"], rows["Q4"]["end_year"]) == (None, 1850)


def test_curated_side_does_not_make_the_other_side_look_inverted():
    rows = _resolve(
        [
            ("Q1", "P571", "+1972-05-20T00:00:00Z", 11),
            ("Q1", "P1366", "Q9", None),
            ("Q9", "P571", "+1960-01-01T00:00:00Z", 11),
        ],
        ["Q1"],
        overrides=pl.DataFrame(
            {
                "entity_id": ["Q1"],
                "start_year": [1950],
                "end_year": [None],
                "is_open_ended": [False],
                "is_open_start": [False],
            },
            schema=OVERRIDE_SCHEMA,
        ),
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (1950, "curation")
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"]) == (1960, "succession")


def test_open_ended_override_drops_every_sourced_end_and_keeps_the_start():
    rows = _resolve(
        [
            ("Q1", "P571", "+1000-01-01T00:00:00Z", 9),
            ("Q1", "P582", "+1521-01-01T00:00:00Z", 9),
            ("Q1", "P1366", "Q9", None),
            ("Q9", "P571", "+1600-01-01T00:00:00Z", 9),
            ("Q2", "P582", "+1521-01-01T00:00:00Z", 9),
        ],
        ["Q1", "Q2"],
        overrides=pl.DataFrame(
            {
                "entity_id": ["Q1"],
                "start_year": [None],
                "end_year": [None],
                "is_open_ended": [True],
                "is_open_start": [False],
            },
            schema=OVERRIDE_SCHEMA,
        ),
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (1000, "P571")
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_precision"], rows["Q1"]["end_source"]) == (None, None, None)
    assert (rows["Q2"]["end_year"], rows["Q2"]["end_source"]) == (1521, "P582")


def test_open_ended_override_keeps_the_start_when_the_sourced_end_falls_before_it():
    # The start (P580, priority 2) is weaker than the end (P576, priority 1): dropping the curated end side must not
    # let the inverted pair discard the start.
    rows = _resolve(
        [
            ("Q1", "P580", "+1800-01-01T00:00:00Z", 9),
            ("Q1", "P576", "+1790-01-01T00:00:00Z", 9),
        ],
        ["Q1"],
        overrides=pl.DataFrame(
            {
                "entity_id": ["Q1"],
                "start_year": [None],
                "end_year": [None],
                "is_open_ended": [True],
                "is_open_start": [False],
            },
            schema=OVERRIDE_SCHEMA,
        ),
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (1800, "P580")
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"]) == (None, None)


def test_open_ended_override_with_an_end_year_raises():
    with pytest.raises(ValueError, match=r"both open-ended and dated: \['Q1'\]"):
        _resolve(
            [],
            ["Q1"],
            overrides=pl.DataFrame(
                {
                    "entity_id": ["Q1"],
                    "start_year": [None],
                    "end_year": [1521],
                    "is_open_ended": [True],
                    "is_open_start": [False],
                },
                schema=OVERRIDE_SCHEMA,
            ),
        )


SOURCED_START_CLAIMS = [
    ("Q1", "P571", "+1620-01-01T00:00:00Z", 9),
    ("Q1", "P1365", "Q8", None),
    ("Q8", "P576", "+1600-01-01T00:00:00Z", 9),
    ("Q1", "P582", "+1790-01-01T00:00:00Z", 9),
    ("Q2", "P571", "+1620-01-01T00:00:00Z", 9),
]


def test_open_start_override_drops_every_sourced_start_and_keeps_the_end():
    rows = _resolve(
        SOURCED_START_CLAIMS,
        ["Q1", "Q2"],
        overrides=pl.DataFrame(
            {
                "entity_id": ["Q1"],
                "start_year": [None],
                "end_year": [None],
                "is_open_ended": [False],
                "is_open_start": [True],
            },
            schema=OVERRIDE_SCHEMA,
        ),
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_precision"], rows["Q1"]["start_source"]) == (
        None,
        None,
        None,
    )
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"]) == (1790, "P582")
    assert (rows["Q2"]["start_year"], rows["Q2"]["start_source"]) == (1620, "P571")


def test_open_start_override_keeps_the_end_when_the_sourced_start_falls_after_it():
    rows = _resolve(
        [
            ("Q1", "P571", "+1800-01-01T00:00:00Z", 9),
            ("Q1", "P582", "+1790-01-01T00:00:00Z", 9),
        ],
        ["Q1"],
        overrides=pl.DataFrame(
            {
                "entity_id": ["Q1"],
                "start_year": [None],
                "end_year": [None],
                "is_open_ended": [False],
                "is_open_start": [True],
            },
            schema=OVERRIDE_SCHEMA,
        ),
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (None, None)
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"]) == (1790, "P582")


def test_open_start_override_with_a_start_year_raises():
    with pytest.raises(ValueError, match=r"both open-start and dated: \['Q1'\]"):
        _resolve(
            [],
            ["Q1"],
            overrides=pl.DataFrame(
                {
                    "entity_id": ["Q1"],
                    "start_year": [1620],
                    "end_year": [None],
                    "is_open_ended": [False],
                    "is_open_start": [True],
                },
                schema=OVERRIDE_SCHEMA,
            ),
        )


def test_open_start_and_open_ended_override_leaves_no_bounds():
    rows = _resolve(
        SOURCED_START_CLAIMS,
        ["Q1"],
        overrides=pl.DataFrame(
            {
                "entity_id": ["Q1"],
                "start_year": [None],
                "end_year": [None],
                "is_open_ended": [True],
                "is_open_start": [True],
            },
            schema=OVERRIDE_SCHEMA,
        ),
    )
    bounds = ("start_year", "start_precision", "start_source", "end_year", "end_precision", "end_source")
    assert [rows["Q1"][column] for column in bounds] == [None] * len(bounds)


def _override(start=None, end=None):
    return pl.DataFrame(
        {
            "entity_id": ["Q1"],
            "start_year": [start],
            "end_year": [end],
            "is_open_ended": [False],
            "is_open_start": [False],
        },
        schema=OVERRIDE_SCHEMA,
    )


@pytest.mark.parametrize(
    ("claims", "override", "expected"),
    [
        (
            [("Q1", "P1365", "Q9", None), ("Q9", "P576", "+1077-01-01T00:00:00Z", 9)],
            _override(end=1076),
            (None, None, 1076, "curation"),
        ),
        (
            [
                ("Q1", "P571", "+1080-01-01T00:00:00Z", 9),
                ("Q1", "P1365", "Q9", None),
                ("Q9", "P576", "+1065-01-01T00:00:00Z", 9),
            ],
            _override(end=1076),
            (1065, "succession", 1076, "curation"),
        ),
        (
            [("Q1", "P1366", "Q9", None), ("Q9", "P571", "+1940-01-01T00:00:00Z", 9)],
            _override(start=1950),
            (1950, "curation", None, None),
        ),
        ([], _override(start=1076, end=1076), (1076, "curation", 1076, "curation")),
    ],
)
def test_curated_year_bounds_the_other_side(claims, override, expected):
    rows = _resolve(claims, ["Q1"], neighbour_claims=claims, overrides=override)
    row = rows["Q1"]
    assert (row["start_year"], row["start_source"], row["end_year"], row["end_source"]) == expected


def test_override_starting_after_its_end_raises():
    with pytest.raises(ValueError, match=r"start after they end: \['Q1'\]"):
        _resolve([], ["Q1"], overrides=_override(start=1100, end=1076))


def test_curated_year_equal_to_a_resolved_bound_is_kept():
    rows = _resolve(
        [("Q1", "P571", "+1076-06-01T00:00:00Z", 9)],
        ["Q1"],
        overrides=_override(end=1076),
    )
    assert (rows["Q1"]["start_year"], rows["Q1"]["start_source"]) == (1076, "P571")


def test_end_falls_back_when_it_precedes_a_curated_start():
    rows = _resolve(
        [("Q1", "P576", "+1900-01-01T00:00:00Z", 9)],
        ["Q1"],
        cliopatria=[("Q1", 1900, 1970)],
        overrides=_override(start=1950),
    )
    assert (rows["Q1"]["end_year"], rows["Q1"]["end_source"]) == (1970, "cliopatria")
