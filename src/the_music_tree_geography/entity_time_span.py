import logging

import polars as pl


logger = logging.getLogger(__name__)

DATE_PROPERTIES = pl.DataFrame(
    {
        "property": ["P571", "P580", "P576", "P582"],
        "side": ["start", "start", "end", "end"],
        "priority": [1, 2, 1, 2],
    },
    schema_overrides={"priority": pl.Int8},
)
PERIOD_PRIORITY = 3
GLOTTOLOG_PRIORITY = 4
INSTANCE_QUALIFIER_PRIORITY = 5
SUCCESSION_PRIORITY = 6
CLIOPATRIA_PRIORITY = 7
# A neighbour only lends its own dated claims (P571/P576, P580/P582): chaining through periods or other neighbours
# would propagate the weakest sources.
NEIGHBOUR_MAX_PRIORITY = 2
YEAR_PATTERN = r"^\+?(-?\d+)-"
# Geological periods (Proterozoic starts at -2.5 billion) overflow Int32 and predate any human tradition.
MIN_YEAR = -10_000_000


def dated_claims(claims: pl.DataFrame) -> pl.DataFrame:
    return (
        claims.join(DATE_PROPERTIES, on="property")
        .with_columns(pl.col("value").str.extract(YEAR_PATTERN, 1).cast(pl.Int64).alias("year"))
        .drop_nulls("year")
        .filter(pl.col("year") >= MIN_YEAR)
        .with_columns(pl.col("year").cast(pl.Int32))
        .select("item_id", "property", "side", "priority", "year", pl.col("time_precision").alias("precision"))
    )


def _best(candidates: pl.DataFrame, side: str, *, latest: bool) -> pl.DataFrame:
    return (
        candidates.filter(pl.col("side") == side)
        .sort(
            "entity_id",
            "priority",
            "year",
            "precision",
            descending=[False, False, latest, True],
            nulls_last=True,
        )
        .unique("entity_id", keep="first", maintain_order=True)
    )


def _bounds(entities: pl.DataFrame, candidates: pl.DataFrame) -> pl.DataFrame:
    """Each side's best candidate. An inverted pair drops its weaker bound (both on equal priority) and falls back to
    that side's next candidate: an end inferred from a successor founded earlier must not close an entity before it
    starts."""
    candidates = candidates.with_row_index("candidate")
    dropped = 0
    while True:
        start = _best(candidates, "start", latest=False)
        end = _best(candidates, "end", latest=True)
        inverted = start.join(end, on="entity_id", suffix="_end").filter(pl.col("year") > pl.col("year_end"))
        if inverted.is_empty():
            break
        weaker = pl.concat(
            [
                inverted.filter(pl.col("priority") >= pl.col("priority_end")).select("candidate"),
                inverted.filter(pl.col("priority_end") >= pl.col("priority")).select(
                    pl.col("candidate_end").alias("candidate")
                ),
            ]
        )
        dropped += weaker.height
        candidates = candidates.join(weaker, on="candidate", how="anti")
    if dropped:
        logger.info("dropped %d bounds that inverted a time span", dropped)
    return (
        entities.join(
            start.select(
                "entity_id",
                pl.col("year").alias("start_year"),
                pl.col("precision").alias("start_precision"),
                pl.col("source").alias("start_source"),
            ),
            on="entity_id",
            how="left",
        )
        .join(
            end.select(
                "entity_id",
                pl.col("year").alias("end_year"),
                pl.col("precision").alias("end_precision"),
                pl.col("source").alias("end_source"),
            ),
            on="entity_id",
            how="left",
        )
        .sort("entity_id")
    )


def _within_curated_bounds(entities: pl.DataFrame, candidates: pl.DataFrame, years: pl.DataFrame) -> pl.DataFrame:
    """Drop the candidates a curated year of the other side rules out: a start after the curated end, or an end before
    the curated start."""
    ruled_out = ((pl.col("side") == "start") & (pl.col("year") > pl.col("curated_end")).fill_null(False)) | (
        (pl.col("side") == "end") & (pl.col("year") < pl.col("curated_start")).fill_null(False)
    )
    marked = candidates.join(
        years.rename({"start_year": "curated_start", "end_year": "curated_end"}), on="entity_id", how="left"
    ).with_columns(ruled_out.alias("ruled_out"))
    best = pl.concat([_best(marked, "start", latest=False), _best(marked, "end", latest=True)])
    affected = best.filter("ruled_out").join(entities, on="entity_id", how="semi")["entity_id"].unique().sort()
    if affected.len():
        logger.warning(
            "%d entities have a resolved bound contradicting a curated year: %s",
            affected.len(),
            affected.head(5).to_list(),
        )
    return marked.filter(~pl.col("ruled_out")).select(candidates.columns)


def _apply_overrides(time_span: pl.DataFrame, overrides: pl.DataFrame) -> pl.DataFrame:
    rules = overrides.select(
        "entity_id",
        pl.col("start_year").cast(pl.Int32).alias("override_start"),
        pl.col("end_year").cast(pl.Int32).alias("override_end"),
        pl.col("is_open_ended").alias("override_open_ended"),
        pl.col("is_open_start").alias("override_open_start"),
    )
    unknown = rules.join(time_span.select("entity_id"), on="entity_id", how="anti")
    if unknown.height:
        logger.warning(
            "%d time span override(s) target unknown entities: %s",
            unknown.height,
            unknown["entity_id"].head(5).to_list(),
        )
    joined = time_span.join(rules, on="entity_id", how="left")
    return (
        joined.with_columns(
            *(
                expr
                for side in ("start", "end")
                for expr in (
                    pl.when(pl.col(f"override_{side}").is_not_null())
                    .then(pl.lit(None, pl.Int8))
                    .otherwise(pl.col(f"{side}_precision"))
                    .alias(f"{side}_precision"),
                    pl.when(pl.col(f"override_{side}").is_not_null())
                    .then(pl.lit("curation"))
                    .otherwise(pl.col(f"{side}_source"))
                    .alias(f"{side}_source"),
                    pl.coalesce(f"override_{side}", f"{side}_year").alias(f"{side}_year"),
                )
            )
        )
        .with_columns(
            pl.when(pl.col(f"override_open_{flag}"))
            .then(pl.lit(None, dtype))
            .otherwise(pl.col(f"{side}_{column}"))
            .alias(f"{side}_{column}")
            for side, flag in (("start", "start"), ("end", "ended"))
            for column, dtype in (("year", pl.Int32), ("precision", pl.Int8), ("source", pl.String))
        )
        .select(time_span.columns)
    )


def _instance_qualifier_candidates(instance_qualifiers: pl.DataFrame, crosswalk: pl.DataFrame) -> pl.DataFrame:
    # A P580 qualifying P31 of a "former commune" dates its abolition, so only the end side is read.
    return (
        instance_qualifiers.filter(pl.col("rank").ne_missing("deprecated") & (pl.col("qualifier_property") == "P582"))
        .with_columns(pl.col("value").str.extract(YEAR_PATTERN, 1).cast(pl.Int64).alias("year"))
        .drop_nulls("year")
        .filter(pl.col("year") >= MIN_YEAR)
        .join(crosswalk, left_on="item_id", right_on="wikidata_id")
        .select(
            "entity_id",
            pl.lit("end").alias("side"),
            pl.lit(INSTANCE_QUALIFIER_PRIORITY, pl.Int8).alias("priority"),
            pl.col("year").cast(pl.Int32),
            pl.col("time_precision").alias("precision"),
            pl.lit("instance_qualifier").alias("source"),
        )
    )


def _succession_candidates(
    claims: pl.DataFrame, neighbour_claims: pl.DataFrame, crosswalk: pl.DataFrame
) -> pl.DataFrame:
    neighbour_dates = (
        dated_claims(pl.concat([claims, neighbour_claims]).unique())
        .filter(pl.col("priority") <= NEIGHBOUR_MAX_PRIORITY)
        .select(pl.col("item_id").alias("neighbour_id"), pl.col("side").alias("neighbour_side"), "year", "precision")
    )
    edges = pl.DataFrame({"property": ["P1365", "P1366"], "neighbour_side": ["end", "start"], "side": ["start", "end"]})
    return (
        claims.join(edges, on="property")
        .filter(pl.col("value") != pl.col("item_id"))
        .join(crosswalk, left_on="item_id", right_on="wikidata_id")
        .join(neighbour_dates, left_on=["value", "neighbour_side"], right_on=["neighbour_id", "neighbour_side"])
        .select(
            "entity_id",
            "side",
            pl.lit(SUCCESSION_PRIORITY, pl.Int8).alias("priority"),
            "year",
            "precision",
            pl.lit("succession").alias("source"),
        )
    )


def _cliopatria_candidates(
    cliopatria: pl.DataFrame, crosswalk: pl.DataFrame, polity_entity_ids: frozenset[str]
) -> pl.DataFrame:
    joined = cliopatria.join(crosswalk, on="wikidata_id").filter(pl.col("entity_id").is_in(list(polity_entity_ids)))
    return pl.concat(
        [
            joined.select(
                "entity_id",
                pl.lit(side).alias("side"),
                pl.lit(CLIOPATRIA_PRIORITY, pl.Int8).alias("priority"),
                pl.col(column).cast(pl.Int32).alias("year"),
                pl.lit(None, pl.Int8).alias("precision"),
                pl.lit("cliopatria").alias("source"),
            ).drop_nulls("year")
            for side, column in (("start", "from_year"), ("end", "to_year"))
        ]
    )


def resolve_time_spans(
    languoids: pl.DataFrame,
    claims: pl.DataFrame,
    entities: pl.DataFrame,
    crosswalk: pl.DataFrame,
    overrides: pl.DataFrame,
    *,
    neighbour_claims: pl.DataFrame,
    instance_qualifiers: pl.DataFrame,
    cliopatria: pl.DataFrame,
    current_entity_ids: frozenset[str],
    polity_entity_ids: frozenset[str],
) -> pl.DataFrame:
    dated = dated_claims(claims)
    own = dated.join(crosswalk, left_on="item_id", right_on="wikidata_id").select(
        "entity_id", "side", "priority", "year", "precision", pl.col("property").alias("source")
    )
    periods = (
        claims.filter(pl.col("property") == "P2348")
        .join(crosswalk, left_on="item_id", right_on="wikidata_id")
        .select("entity_id", pl.col("value").alias("period_id"))
        .join(dated, left_on="period_id", right_on="item_id")
        .select(
            "entity_id",
            "side",
            pl.lit(PERIOD_PRIORITY, pl.Int8).alias("priority"),
            "year",
            "precision",
            pl.lit("period").alias("source"),
        )
    )
    documentation = pl.concat(
        [
            languoids.select(
                pl.col("glottocode").alias("entity_id"),
                pl.lit(side).alias("side"),
                pl.lit(GLOTTOLOG_PRIORITY, pl.Int8).alias("priority"),
                pl.col(column).cast(pl.Int32, strict=False).alias("year"),
                pl.lit(None, pl.Int8).alias("precision"),
                pl.lit("glottolog").alias("source"),
            ).drop_nulls("year")
            for side, column in (("start", "first_year_of_documentation"), ("end", "last_year_of_documentation"))
        ]
    )
    candidates = pl.concat(
        [
            own,
            periods,
            documentation,
            _instance_qualifier_candidates(instance_qualifiers, crosswalk),
            _succession_candidates(claims, neighbour_claims, crosswalk),
            _cliopatria_candidates(cliopatria, crosswalk, polity_entity_ids),
        ]
    )

    dropped = (
        (pl.col("side") == "end")
        & (pl.col("priority") >= INSTANCE_QUALIFIER_PRIORITY)
        & pl.col("entity_id").is_in(list(current_entity_ids))
    )
    dropped_entities = candidates.filter(dropped)["entity_id"].n_unique()
    if dropped_entities:
        logger.info("dropped inferred ends of %d current entities", dropped_entities)
        candidates = candidates.filter(~dropped)

    contradictory = overrides.filter(pl.col("is_open_ended") & pl.col("end_year").is_not_null())
    if contradictory.height:
        raise ValueError(f"time span overrides both open-ended and dated: {contradictory['entity_id'].to_list()}")
    contradictory_start = overrides.filter(pl.col("is_open_start") & pl.col("start_year").is_not_null())
    if contradictory_start.height:
        raise ValueError(f"time span overrides both open-start and dated: {contradictory_start['entity_id'].to_list()}")

    years = overrides.select("entity_id", pl.col("start_year").cast(pl.Int32), pl.col("end_year").cast(pl.Int32))
    reversed_years = years.filter(pl.col("start_year") > pl.col("end_year"))
    if reversed_years.height:
        raise ValueError(f"time span overrides start after they end: {reversed_years['entity_id'].sort().to_list()}")
    # A curated side replaces whatever is resolved for it, so its candidates must not make the other side look inverted.
    curated = pl.concat(
        [
            overrides.filter(
                pl.col(f"{side}_year").is_not_null()
                | (pl.col("is_open_ended") & pl.lit(side == "end"))
                | (pl.col("is_open_start") & pl.lit(side == "start"))
            ).select("entity_id", pl.lit(side).alias("side"))
            for side in ("start", "end")
        ]
    )
    candidates = candidates.join(curated, on=["entity_id", "side"], how="anti")
    candidates = _within_curated_bounds(entities, candidates, years)

    return _apply_overrides(_bounds(entities, candidates), overrides)
