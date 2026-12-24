# TheMusicTree geography

Geographic evidence and spatial processing extracted from the Apache-2.0
`BehindTheMusicTree/the-music-tree-pipelines` geohistory pipeline.

This supports cultural and historical geography: cultural areas can overlap and
change over time, and their memberships need not match administrative or
statistical regions. Spatial containment is a separate relation from cultural
affiliation. Callers supply explicit curated affiliations; the processing layer
does not derive them from polygons or impose a single regional partition.

The base package exposes immutable records and pure place-anchoring and overview-planning
functions without Django, Polars, NumPy or Shapely. Install the `processing` extra for
reference land processing, Wikidata statement classification and historical
time-span/succession transforms.

Geographic relationships are evidence, not musical membership. Unknown periods
remain unknown; conflicting evidence remains explicit. Succession, display
geometry and overlap alone do not prove containment. Entity IDs, provenance,
statement ranks and existing processing results are preserved.

Pipelines retains ingestion, credentials, scheduling, artifact paths, curated
inputs and musical interpretation. Generated datasets stay outside this repo.

## Ownership and compatibility

The processing modules preserve the geohistory algorithms, source names, ranks,
entity IDs and temporal precision from pipelines commit
`d382634`. Pipelines owns Bronze schemas, loading curated overrides, orchestration,
Parquet paths and musical interpretation. Callers pass frames and overrides into
`entity_time_span.resolve_time_spans` and `entity_succession.resolve_succession`;
these functions return frames without reading or writing artifacts. Unknown dates
stay null, and succession edges remain evidence rather than musical membership.

`resolve_time_spans` takes three further keyword-only frames: `neighbour_claims`
(date claims of replaced/replacing items outside the entity set),
`instance_qualifiers` (`P582` qualifying `P31`) and `cliopatria`
(`wikidata_id, from_year, to_year`, a null `to_year` meaning ongoing). Per side,
the lowest priority wins: `P571`/`P576` (1), `P580`/`P582` (2), `period` (3),
`glottolog` (4), `instance_qualifier` (5, end only), `succession` (6: start from
the end of a `P1365` predecessor, end from the start of a `P1366` successor, using
only the neighbour's own priority 1-2 dates; `neighbour_claims` is merged with
`claims`), `cliopatria` (7, no precision, polities only); curated overrides always win. An override frame carries `entity_id`, `start_year`,
`end_year` and the booleans `is_open_start` and `is_open_ended`. `is_open_start: true` leaves the entity without a
start (`start_year`, `start_precision` and `start_source` null whatever the sources say) and raises together with a
`start_year`. `is_open_ended: true` leaves the entity without an end (`end_year`, `end_precision` and `end_source` null
whatever the sources say) and raises together with an `end_year`. `current_entity_ids` (required keyword) lists entities that still
exist: for them the inferred ends (priority 5-7) are dropped, so only their own
`P576`/`P582` or a curated override can end them; start dates are unaffected. `polity_entity_ids` (required keyword, `frozenset[str]`) lists the
polity entities: only they take a `cliopatria` date, since a Cliopatria QID often names a
people, region or city rather than the polity.
A span whose best start falls after its best end drops the bound of weaker
priority (both on equal priority) and takes that side's next candidate, so an end
inferred from a successor founded earlier never closes an entity before it starts.
A curated year removes the resolved candidates of the other side that it rules out (a start after a curated end, an end before a curated start), and a curated start after its end raises.

The recorded staging-anchor regression stays in pipelines because it validates
its Wikidata Bronze producer schema. Standalone processing tests here use local
synthetic inputs; neither pipelines nor Django is a runtime/test dependency.

Source data is not redistributed. Natural Earth, Glottolog, Cliopatria and
Wikidata keep their upstream licenses and attribution; processing records retain
source provenance. See [NOTICE](NOTICE) for the code's extraction provenance.

## Development

`uv sync --extra processing` then `uv run pytest` and `uv run ruff check .` /
`uv run ruff format --check .`. Python 3.12 and 3.14 are supported. CI builds the sdist and wheel, verifies
base-wheel imports in an environment with no processing dependencies, and runs
the processing suite against the installed wheel outside the source checkout.
`lint / check`, `Tests success`, `org-conformance / org-conformance` and `pr-title / check` are the
required checks for pull requests targeting `main`, as declared in github-config.

Pull requests touching only `AGENTS.md` or `CHANGELOG.md` (or both) skip pytest,
coverage, actionlint and both wheel jobs. The allowlist in `.github/pr-route.json`
is read from the PR base commit. `README.md` stays on the full path because it
supplies wheel metadata. Any other path, including either side of a rename,
a symlink or submodule change, or an unavailable diff runs the full suite. Lint, organization conformance and
PR title checks still run, and `Tests success` verifies the selected path.

## Place anchor resolution

`resolve_place_anchors(graph, overviews, anchors)` turns one genre's place anchors into the kept anchors (the deepest; an
antichain) and the redundant ones, each naming the kept anchors it covers. A kept anchor targets its place's overview
from `overviews`, or `None` when that overview must be generated. `PlaceGraph` holds the dated place graph: an edge holds
only in the years both places and its own span exist, so a place may cover another in some years and not in others.
Unknown IDs raise `UnknownPlaceError`. Building the graph raises `ValueError` for a self-link, an edge naming an unknown
place, an edge whose span overlaps neither place's lifetimes (one such edge aborts the whole build, not just its
branch), or a cycle active in some year.

## Overview path

`plan_overviews(hierarchy, overviews, labels, places, root_overview_id)` returns the overviews to create for places and
the path above them: for each, the place ID, overview ID, name and parent overview IDs, sorted by place ID.
`PlaceHierarchy` holds the undated DAG of immediate parents and rejects cycles. `overviews` maps places to their
existing overviews and is always given by the caller, since an existing ID may differ from `overview_id(place)`. A
requested place, or a place to create, absent from `labels` raises `UnknownPlaceError`, and a created ID already held by
another overview raises `ValueError`. `missing_places`, `overview_parents`, `overview_id` and `overview_name` expose the
parts.

The function only creates overviews. It requires that every ancestor of an existing overview has one: it never moves an
existing overview under a created one. It ignores curated prohibitions, which the caller applies.

## Distribution

Releases use an annotated `v<version>` Git tag and a GitHub Release with wheel and
sdist assets. There is no PyPI publication or deployment. Consumers install from
the public Git repository at the release tag and commit their resolved lockfile.
No runtime service or database is added.

Release Please opens a release PR on `main` from `feat:`/`fix:` PR titles; CI
auto-merges it. The merge updates the `pyproject.toml` and `uv.lock` versions and
`CHANGELOG.md`. The shared tag automation creates the annotated tag and
`publish.yml` builds with `uv build` and publishes the GitHub Release with the
wheel and sdist; both are activated in a follow-up change, and until then no tag
or Release is created automatically. Consumer release pins still require
explicit approval.

Verify the remote tag's dereferenced commit before updating any consumer. On a
partial publication, reuse the same tag and upload only missing assets; never
move a released tag. Consumers can roll back by restoring their prior dependency
and lockfile together. Do not merge consumers until their frozen install works.
