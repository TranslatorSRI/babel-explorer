# AGENTS.md

Guidance for coding agents working in this repository. `CLAUDE.md` points here, so Claude Code
reads it too.

## Project Overview

babel-explorer is a CLI for asking Babel **why** it considers two identifiers the same thing. It
reads Babel's intermediate Parquet files through DuckDB and, optionally, enriches the results
with labels from NodeNorm. It is a read-only diagnostic tool: it never writes to a Babel release
and never changes what Babel decided.

It also ships a static web site (`web/`, Astro + Vue) for the tools that need only a public API
and so can run in the browser; see [Astro/Vue frontend](#astrovue-frontend-web).

## Domain context

If you have not worked in the Translator ecosystem, read this before the code — the terms below are
used throughout it without explanation.

**Babel** builds *cliques*: equivalence sets of identifiers across biomedical vocabularies,
"recognizing that MESH:D014867 and DRUGBANK:DB09145 both refer to water". A clique carries a
**preferred identifier**, a **Biolink type**, and the list of equivalent identifiers. Which member
becomes preferred is decided by the `id_prefixes` order in the Biolink Model, not by this tool.

**Concords** are the asserted cross-reference edges that *feed* clique building — the inputs, not
the output. This distinction is the whole point of babel-explorer, and it cuts both ways:

> Babel's own `AGENTS.md` says to answer clique-membership questions "from a finished build — the
> compendia themselves, the DuckDB `Edge` table, or Node Normalization — never from the concords
> that fed it."

So `xrefs` answers **"what did Babel read that made it think these are the same?"** — which is
exactly what you want when a merge looks wrong. It does *not* tell you what Babel finally decided.
For that, ask NodeNorm: `--labels` and `test-concord` do. Do not "improve" `xrefs` into a clique
oracle; it is deliberately reporting the evidence, not the verdict.

**NodeNorm** (the NodeNormalization service) serves the finished cliques: give it a CURIE, get back
the preferred CURIE, the equivalent identifiers, and Biolink types. Its data "is created by
Babel" — each deployment is built from one specific Babel release, which is why a version skew
between it and the Parquet files matters, and why `/status` reporting `babel_version` is what this
tool checks. **Conflation** merges cliques that are distinct but usually wanted together;
`nodenorm.py` requests both kinds on every call (`conflate` for GeneProtein,
`drug_chemical_conflate` for DrugChemical).

### What this tool reads

A Babel release is a dated directory (`2026jul22`). This tool uses three files from `duckdb/`
inside one:

| File | Contents |
|---|---|
| `Concord.parquet` | One row per asserted cross-reference: `filename`, `subj`, `pred`, `obj`. `filename` is the concord file the edge came from, which is why `xrefs` can show provenance. |
| `Identifiers.parquet` | Per-identifier records; schema varies by release, so `IdentifierRecord` reads columns dynamically. |
| `Metadata.parquet` | Small; downloaded alongside Concord by the integration fixtures. |

**These three files are not documented upstream** — neither Babel's `README.md` nor its
`releases/ARTIFACTS.md` describes them. The schema above is what *this* repository's code assumes,
verified against real files, not a contract Babel has published. Treat a release that disagrees as
a real possibility rather than a bug in the reader, and see [Testing](#testing): a release can
publish `Concord.parquet` without `Identifiers.parquet`.

### Upstream repositories

- **[NCATSTranslator/Babel](https://github.com/NCATSTranslator/Babel)** — builds the cliques and
  the files this tool reads. Its `AGENTS.md` is the best short account of the pipeline and of how
  preferred CURIEs are chosen.
- **[NCATSTranslator/NodeNormalization](https://github.com/NCATSTranslator/NodeNormalization)** —
  the service behind `--labels`, `test-concord` and the version check.
- **[NCATSTranslator/NameResolution](https://github.com/NCATSTranslator/NameResolution)** — name →
  CURIE lookup, built on NodeNorm. Used only by the `viewer` command, for the search box's
  autocomplete: nothing else in this tool starts from a name rather than a CURIE.

Release naming, `latest`, and `VERSION.txt` are conventions this tool relies on but that are not
documented in any of those repositories — see [Babel versions](#babel-versions) for what it
actually does with them.

## Development Setup

This project uses **uv** for package management:

```bash
# Install dependencies, including the `dev` (test) and `lint` groups
uv sync

# Configure the Babel and NodeNorm endpoints
cp env.default .env

# Run the CLI
uv run babel-explorer --help
```

## Configuration

`BABEL_RELEASES_URL`, `BABEL_VERSION`, `BABEL_LOCAL_DIR`, `BABEL_CHECK_DOWNLOAD`, `NODENORM_URL`,
`NAMERES_URL` and `BABEL_ALLOW_VERSION_MISMATCH` are read from `.env` (via `python-dotenv`,
loaded in the `cli()` group) or the environment. Each is also a command-line option, and
precedence runs **flag > environment variable > `.env` > built-in default**.

The release actually queried — the **effective Babel URL** — is
`BABEL_RELEASES_URL.rstrip("/") + "/" + BABEL_VERSION + "/"`, composed by `resolve_babel_url()`
(`cli.py`) on top of the pure `compose_babel_url()` (`core/downloader.py`). `compose_babel_url`
lives in the downloader rather than the CLI because `tests/constants.py` needs the same
composition and must not import Click to get it.

`--babel-url` overrides the composed pair with a complete URL, for a tree that does not follow the
releases-directory layout. It has **no `envvar=`, on purpose**: two variables already feed the
composed URL, and a third that silently outranked both would make "which release am I querying?"
unanswerable from the environment alone. Do not add one. `BABEL_URL` was the single pre-refactor
setting and is now inert; `cli()` warns if it is still set so it does not fail silently.

`env.default` ships with the **public** Babel URL only. Public Babel releases do not currently
publish the DuckDB Parquet files this tool needs, so Translator team members must contact the
Babel developers for the Translator-specific releases URL and set `BABEL_RELEASES_URL` to it.
Never commit that URL to this repository.

## Babel versions

The Babel version behind the effective Babel URL is resolved by `resolve_babel_version()`
(`core/downloader.py`), which reads `VERSION.txt` (`Babel 2026jul22`) and falls back to the final
path segment for older trees that predate it. `latest/` resolves to whatever release it currently
points at. That fallback segment is now exactly `BABEL_VERSION`, so a pinned release still
resolves when `VERSION.txt` is unreachable, while `latest` yields `None` as before.

`BABEL_LOCAL_DIR` holds **one Babel release at a time**, recorded in a `.babel-version` marker.
When the release changes, the downloader re-validates every cached file against the new release and
re-downloads only what actually changed — the multi-gigabyte Parquet files are never deleted
speculatively. Downloads land in a sibling `.tmp` and are promoted with `os.replace`, so a partial
file is never visible as the real one.

Those rules are load-bearing and each records a specific failure — a corrupt or cross-release
Parquet that then passes every freshness check, permanently. See
**[docs/Downloading.md](docs/Downloading.md)** before changing anything in `core/downloader.py`,
`sync_cache_version()`, `_is_within_freshness()` or the resume path.

`BabelExplorerGroup.invoke()` turns `requests.RequestException` into a `ClickException`, so an
unreachable NodeNorm reports an error rather than a traceback. In practice only NodeNorm reaches
it: the downloader handles its own network failures, while NodeNorm deliberately lets HTTP errors
propagate so a failed lookup is not cached. `get_babel_version()` swallows its own errors, so an
unreachable NodeNorm passes the version check below and only fails part-way through the query.

`xrefs` fails when NodeNorm's `status` endpoint reports a different `babel_version` than the Babel
being queried, since labels and cliques would not match the cross-references. Pass
`--allow-version-mismatch` to proceed anyway. The check is skipped when NodeNorm is not consulted
(`xrefs` without `--labels`, including `--recurse`, which is served entirely by DuckDB; and `ids`
without `--labels`) or when either version is unavailable.

## Commands

### Running the Application

`README.md` documents every command and flag with worked examples; it is the user-facing reference
and is kept current. Do not restate it here — this file covers what an agent needs *beyond* the
README.

### Development Commands

```bash
# Run all tests (includes large file downloads)
uv run pytest -v

# Run unit tests only (fast, no network)
uv run pytest -v -m "not integration"

# Run integration tests without the Identifiers.parquet download
uv run pytest -v -m "integration and not slow"

# Run a single test file
uv run pytest -v tests/test_nodenorm.py

# Run serially, e.g. to read one test's output
uv run pytest -v -n0 tests/test_nodenorm.py
```

`[tool.pytest.ini_options]` sets `addopts = "-n auto --max-worker-restart=0"`, so every run is
parallel by default. Disable it with `-n0`, **not** `-p no:xdist` — unloading the plugin leaves
the already-parsed options behind and pytest exits with `unrecognized arguments: -n`. See
[Testing](#testing) for why worker restarts are off.

### Linting

**Run these before committing or pushing.** CI checks them on every PR, and a push
that skips them turns the PR red for reasons unrelated to the change under review.

```bash
uv run ruff check          # Python lint
uv run ruff check --fix    # Python auto-fix
uv run ruff format --check # Python format check
uv run ruff format         # Python auto-format
uv run actionlint          # .github/workflows/*.yml
```

**For a workflow with no `pull_request` trigger, actionlint is the only check it gets before
it merges.** Scheduled and `workflow_run` runs use the copy on `main`, a `push` trigger limited
to `main` fires only after the merge, and GitHub offers a workflow for `workflow_dispatch` only
once it is on `main`. So in `deploy.yml`, `live-check.yml` or `update-prefix-map.yml` a broken
step reference or `if:` expression otherwise surfaces as a failed run after the merge.

The linters live in their own `lint` dependency group, which the CI test jobs skip with
`UV_NO_GROUP=lint`. `actionlint-py` publishes no wheels: building it downloads the actionlint
binary from GitHub releases (checked against checksums it ships), so a GitHub outage would
otherwise fail unit tests that never run actionlint. Two things keep that build reproducible:

- **Its build tools are pinned** by `build-constraint-dependencies` in `pyproject.toml`, which
  `uv.lock` records. `uv.lock` alone pins only the sdist, and actionlint-py's build-system
  requirements have no upper bounds. Bumping actionlint-py means re-resolving that list.
- **shellcheck and pyflakes come from the `lint` group** (`shellcheck-py`, `pyflakes`).
  actionlint silently skips the checks whose tool is not on `PATH`, so without them a local run
  checks less than CI does, and CI's checks change with the runner image.

Run them over the whole repository, not just the files you touched — `[tool.ruff]` in
`pyproject.toml` sets the scope. If `ruff format` reports files you did not edit, the repository
had drifted; commit that reformatting separately from your change so review stays readable, and
do not silently revert it.

Rules are `E`, `F`, `I` (import sorting) and `UP` (pyupgrade), with `E501` left to the formatter.
Line length is ruff's default of 88. `*.md` is excluded, because ruff 0.16+ reformats Python
inside Markdown code blocks and this repository's snippets are illustrative fragments.

## Console Output Format Conventions

### Label display

When a human-readable label is shown alongside a CURIE in console output, it always appears **immediately after the CURIE, in double quotes**:

```
MONDO:0004979 "asthma"  skos:exactMatch  EFO:0000270 "asthma"
```

This applies everywhere labels appear: `xrefs --labels`, `xrefs --paths --labels`, `ids --labels`, and `test-concord`.

`--paths` is console-only; combining it with `--format json`/`tsv`/`csv` is rejected up front rather
than silently emitting the full cross-reference list. It also needs at least two CURIEs, and that
is checked in the same place, before `make_downloader()` — `--paths` implies `--recurse`, so
finding out inside `_print_paths()` would cost a multi-gigabyte download and a full recursive query
before rejecting the run.

**When a label is absent, omit it entirely** — do not substitute a placeholder like `-` or `""`. A CURIE with no label renders as just the bare CURIE.

**Escaping:** embedded backslashes are escaped as `\\` and embedded double quotes as `\"`. Downstream tools can parse labels with the regex `"([^"\\]|\\.)*"`.

**Do not** use parentheses `(label)` or any other delimiter — double quotes are the sole convention.

## Architecture

### Core Components

1. **BabelDownloader** (`src/babel_explorer/core/downloader.py`):
   - Downloads Babel intermediate files from a remote HTTP(S) server using Python's `requests` library (streaming downloads)
   - Caches files locally in a configurable directory (default: `data/`), one Babel release at a time
   - Locks the cache across processes (a shared cache lock plus a per-file lock, `flock` on
     POSIX and `msvcrt` on Windows), so concurrent CLI runs and xdist workers neither download
     over each other nor sweep away each other's `.tmp`. See "Concurrent runs" in
     [docs/Downloading.md](docs/Downloading.md)
   - Caching is on disk, keyed by ETag and the `.meta` sidecars — not in memory. Only
     `babel_version` is memoised, via `functools.cached_property`
   - Resolves the Babel version (`resolve_babel_version`) and refreshes the cache when it changes (`sync_cache_version`)
   - Raises `MissingBabelFileError` on **any** 404, not just `duckdb/` paths, so a release that
     omits a file it is asked for reports that rather than a bare HTTP error

2. **BabelXRefs** (`src/babel_explorer/core/babel_xrefs.py`):
   - Main query engine for cross-references
   - Uses DuckDB to query Parquet files (`Concord.parquet`, `Identifiers.parquet`)
   - Supports recursive expansion of cross-references via a single `WITH RECURSIVE` query
   - Uses ephemeral in-memory DuckDB connections, opened by `BabelXRefs._connect()`. No
     database is persisted, but larger-than-memory queries spill to disk: `_connect()` sets
     `temp_directory` to `<BABEL_LOCAL_DIR>/duckdb-spill/`, because DuckDB's default is
     `.tmp` in the *current working directory* and a `--recurse` run materialises the whole
     multi-gigabyte Concord relation

3. **NodeNorm** (`src/babel_explorer/core/nodenorm.py`):
   - Integration with NodeNormalization API (https://nodenormalization-sri.renci.org/)
   - Fetches labels, biolink types, and equivalent identifiers for CURIEs
   - Caches normalisation results, identifiers and cliques in per-instance dicts; a new
     `NodeNorm` object is the way to get uncached results
   - `get_babel_version()` reads the `status` endpoint to report which Babel release it was built from
   - Optional component for label enrichment

4. **NameResolver** (`src/babel_explorer/core/nameres.py`):
   - Thin client for Name Resolution's `lookup` endpoint, used only by `viewer`
   - Configured by `NAMERES_URL` / `--nameres-url`

5. **ViewerService** (`src/babel_explorer/viewer.py`):
   - Local graph viewer served by the `viewer` command, on the standard library's
     `ThreadingHTTPServer`. It adds **no dependency**: the browser code
     (`src/babel_explorer/web/{index.html,app.js,styles.css}`) is hand-written, loads nothing
     from a CDN, and is read back through `importlib.resources`, not an installed static-file
     server. Keep it that way — this is a diagnostic tool, not a web application
   - **Clique first, concordance on request.** The initial graph is the query CURIE's NodeNorm
     clique plus only the Concord edges whose *both* endpoints are in it; the recursive Babel
     expansion runs lazily when the user asks for it. That ordering is the clique/concord
     distinction above made visible — what Babel decided, then the evidence behind it
   - Graph queries run in a one-worker `ThreadPoolExecutor` and are polled through
     `/api/graph-status`, because a `--recurse` query outlives any reasonable HTTP timeout.
     `_graph_lock` then serialises the DuckDB work: concurrent queries over the same
     multi-gigabyte Parquet only compete for memory and spill

6. **CLI** (`src/babel_explorer/cli.py`):
   - Click-based command-line interface
   - Four main commands: `xrefs`, `ids`, `test-concord`, `viewer`

### Data Flow

1. User provides CURIEs via CLI; `BABEL_RELEASES_URL` + `BABEL_VERSION` / `NODENORM_URL` come from `.env` or the environment, and are composed into the effective Babel URL
2. BabelDownloader resolves the Babel version, refreshes the cache if it changed, and ensures required Parquet files are downloaded
3. BabelXRefs queries files using DuckDB
4. If `--labels` is set, NodeNorm is queried for additional metadata (`--recurse` alone does not consult NodeNorm — the recursive expansion is a single DuckDB query)
5. Results are printed to stdout

### Key Design Patterns

- **Lazy downloading**: files are only downloaded when first accessed
- **Recursive expansion**: `--recurse` follows cross-references transitively in a single
  `WITH RECURSIVE` DuckDB query rather than a Python loop

### Astro/Vue frontend (`web/`)

A separate npm project, deployed to GitHub Pages at <https://translatorsri.github.io/babel-explorer/>
by `.github/workflows/deploy.yml` (pushes to `main` touching `web/` or `config/`, releases, and
`workflow_dispatch`). It has no Python dependency: each page in `web/src/pages/` hosts one Vue
island (`client:only="vue"`) that calls NodeNorm or NameRes directly with `fetch()`.

- **Instance URLs** come from `config/translator-endpoints.json`, imported at build time. That file
  is the one place to add or move a deployment; the planned server API (#9) reads it too. A new
  environment key also needs one `ENVIRONMENTS` entry in `web/src/lib/instances.ts` (labels,
  order, primary or extended), which a test enforces. The CLI does not:
  it takes a single `NODENORM_URL` from `.env`.
- **Tests** are Vitest + @vue/test-utils + happy-dom, co-located in `__tests__/` directories and
  run by the `web` job in CI. Recorded API responses live in `tests/fixtures/` at the repo root so
  Python tests can share them; `web/tests/README.md` catalogues them.
- **Live checks** (`npm run test:live`, `npm run test:e2e`) test the published site and the
  NodeNorm/NameRes interface it relies on against the real services, daily via
  `.github/workflows/live-check.yml`. They are excluded from `npm test` and PR CI on purpose;
  see "Live checks" in `web/tests/README.md`.
- **`astro dev` and `astro preview` run in the background when an agent starts them.** Astro 7
  detects coding agents (`AI_AGENT`, `CLAUDECODE`, …) and turns `npm run dev` and
  `npm run preview` into daemons that return immediately and keep the port, so a second run
  hits the lock. `npx astro dev stop` / `npx astro preview stop` stops one (`npx astro dev logs`
  shows its output). Pass `--ignore-lock` (`npm run dev -- --ignore-lock`) for a foreground
  server, as `playwright.config.ts` does for preview.
- **Node 22.23.4 or later.** Astro 7's CLI refuses to start on anything older, and npm only
  warns about `engines`. `web/.nvmrc` holds `22`, and every workflow reads it with
  `check-latest: true`; without that, `setup-node` uses whichever 22.x the runner has cached.
- **`compressHTML: true` in `astro.config.mjs` is load-bearing.** Astro 7's default runs prose
  into links on the next line ("using the<a>…"). `scripts/check-build-whitespace.mjs` runs as
  `postbuild` and fails the build, the deploy included, if that happens.
- `web/README.md` covers development, the component layout and how to add a tool;
  `web/FUTURE.md` lists deferred features.

```bash
cd web && npm install
npm run dev        # http://localhost:4321/babel-explorer/
npm test
npm run typecheck  # vue-tsc; tests and build do not check types
npm run build      # web/dist/
```

## Testing

### Test Structure

Tests live in `tests/` and are split into fast **unit tests** (mocked, no network) and slower **integration tests** (real downloads and API calls). Pytest markers control which tests run:

- **`@pytest.mark.integration`** — requires network access (downloads Parquet files or calls NodeNorm API)
- **`@pytest.mark.slow`** — downloads `Identifiers.parquet`, the largest file Babel publishes

Note that `not slow` is *not* the same as "small". `Concord.parquet` is itself multi-gigabyte in
current releases (4.6 GB in `2026jul22`) and its tests are not marked slow, because excluding them
would leave the non-slow integration set covering nothing that touches real data. Budget for that
before pointing CI at a Babel that publishes the Parquet files (see #18 and #28).

Do not record per-file test counts here — they drift silently and then mislead. Get them on demand:

```bash
uv run pytest --collect-only -q -m "not integration"   # unit test count
uv run pytest --collect-only -q                        # full count
```

**Integration tests skip when the composed Babel URL points at a release that does not publish
`duckdb/Concord.parquet`**, which is the case for every public release right now. A run reporting
a couple of dozen skips is the expected result without a Translator `BABEL_RELEASES_URL` in `.env`, not a
broken test environment.

**A release can publish one DuckDB file without the other.** `2026jul22` serves a 4.6 GB
`Concord.parquet` with no `Identifiers.parquet` beside it, so "does this release have the Parquet
files?" is not one question. Every DuckDB file goes through `_download_or_skip()`, which skips on
the `MissingBabelFileError` the downloader already raises on a 404.
`shared_downloader` answers only the genuinely session-wide question — is the server reachable —
and deliberately probes the release root rather than a specific file, so it cannot be mistaken for
a publication check. Do not collapse these back into one up-front probe: the non-slow integration
tests run perfectly well against a release that lacks `Identifiers.parquet`.

**A full run re-downloads everything.** `pytest_sessionfinish` deletes `data/test`, so each
`uv run pytest` with a Babel release configured pays the multi-gigabyte download again (~9 minutes
for `2026jul22`). Use `-m "not integration"` while iterating, and budget for the full run.

**Only one pytest session may touch `data/test` at a time.** It is a fixed path shared by every
run, not a per-run temporary directory, and `pytest_sessionfinish` deletes it at the end of the
session. The downloader's cache lock does not help: it lasts for one download, not a session,
and cannot stop `pytest_sessionfinish` deleting the directory under another run.

`pytest_sessionfinish` skips the cleanup when the session selected no `integration` tests, so the
fast `-m "not integration"` loop you run while editing is safe alongside a long integration run.
**Do not remove that guard.** Without it, every unit run — the most frequent command in this
repository — silently deletes a multi-gigabyte download in progress in another terminal, and the
integration run just starts over, looking like a downloader bug rather than an unrelated `pytest`
invocation two windows away. This was diagnosed twice as a resume defect before the real cause
turned up.

Two concurrent *integration* runs still clash, and nothing here prevents that:

- **Detect it**: `du -sh data/test` going *down* instead of up, and a run sailing well past the ~9
  minutes it should take. `ps -eo pid,etime,command | grep "[p]ytest"` showing two sets of workers
  with different `etime` values confirms it.
- **Avoid it**: check for a run already in flight before starting one, and never `rm -rf data/test`
  to "start clean" without checking first — that is the fastest way to corrupt a run in progress.
- **Recover**: kill every pytest process, `rm -rf data/test`, and start exactly one run. Nothing
  outside `data/test` is affected, so no repository or cache state needs repairing.

**Recursive integration tests run one at a time.** `get_curie_xrefs(..., recurse=True)`
materialises the whole Concord relation in DuckDB, and DuckDB sizes its memory limit at 80% of
physical RAM *per process*, as if it had the machine to itself. With `-n auto`, xdist handed
several of these tests to different workers at once and a 32 GB machine ran out of memory, while
`-n 1` passed. So every test that runs a recursive query against real data takes the
`recursive_query_lock` fixture (`tests/conftest.py`), an exclusive file lock that makes the
others wait. **A new test that recurses over real Parquet must take that fixture.** The direct
lookups (`recurse=False`) stream a filtered scan and run in parallel safely.

Do not replace the lock with `@pytest.mark.xdist_group` and `--dist loadgroup`. That was tried
first and does nothing on pytest 9.2 with xdist 3.8.0: xdist groups tests by rewriting
`item._nodeid`, which pytest 9 no longer reads, so the "grouped" tests still ran on different
workers at once and crashed exactly as before, with no warning
([pytest-xdist#1407](https://github.com/pytest-dev/pytest-xdist/issues/1407)). Grouped
tests normally get an `@group` suffix on their node IDs in `-v` output; if a future xdist
release fixes this, that suffix is how to tell.

`--max-worker-restart=0` goes with it. xdist otherwise replaces a crashed worker up to four
times per worker, and here a crash means memory exhaustion, so each replacement walked back into
the same pressure and the run never finished. Now the first crash ends the run with an error.

### Test Infrastructure

- **`tests/conftest.py`** — Session-scoped fixtures that download Parquet files once and share them across all integration tests. `shared_downloader` HEADs the release root and skips the session if the server is unreachable; `_download_or_skip()` then skips per file if the release does not publish it. `nodenorm` probes `status` the same way, so a NodeNorm outage skips rather than reddening CI. Teardown removes the `data/test/` directory so the next run starts fresh — see the concurrency warning above before running two suites at once. The fixtures take no lock of their own: `BabelDownloader` locks the cache across processes, so one xdist worker downloads each file while the rest wait.
- **`tests/constants.py`** — Shared constants (URLs, file paths) and `load_curies()` helper.
- **`tests/data/valid_curies.txt`** — One CURIE per line (`#` comments allowed). Integration tests are parametrized over this list — adding a new line automatically expands test coverage.

### Key Dataclasses

- **`Identifier`** — Frozen dataclass for a normalized NodeNorm entry (curie, label, biolink_type, taxa, description). Returned by `NodeNorm.get_identifier()` and `get_clique_identifiers()`.
- **`CrossReference`** — Frozen dataclass for Concord.parquet rows (filename, subj, pred, obj)
- **`LabeledCrossReference`** — Extends CrossReference with labels and biolink types from NodeNorm
- **`IdentifierRecord`** — Frozen dataclass for Identifiers.parquet rows (curie + dynamic extra fields, plus `nodenorm_label` under `--labels`). Returned by `BabelXRefs.get_curie_ids()`. The NodeNorm label is *not* called `label`: Identifiers.parquet has its own `label` column, which lands in `extra_fields` and would collide with it once the record is flattened for json/tsv/csv.

## Dependency updates

The web site's npm dependencies end up in visitors' browsers, and `deploy.yml` publishes
whatever `main` builds, so a vulnerable or hijacked package matters here more than it would in a
CLI. Dependabot watches three ecosystems, configured in `.github/dependabot.yml`: npm in `web/`,
uv at the root, and GitHub Actions.

**Half of the setup is not in any file.** *Dependabot alerts* and *Dependabot security updates*
are repository settings (Settings → Advanced Security). Without them `dependabot.yml` produces
only routine version bumps, and nothing reacts to a new advisory. If Dependabot has gone quiet,
check those settings first. Both were off when `dependabot.yml` was added in November 2026, by
which time `web/` had built up 28 npm advisories, and turning them on is a separate step that
no commit records. Check the settings themselves rather than assuming that step was taken.

- **Security updates ignore `schedule` and `cooldown`.** They open as soon as an advisory
  matches. The weekly schedule and the `cooldown` apply only to version updates, and the
  cooldown is there so that a release hijacked upstream is usually pulled before a routine bump
  can deploy it. Do not shorten or remove it to get fixes faster: fixes already bypass it. npm
  and uv wait 7 days, or 14 for a major. GitHub Actions waits 7 days for every update, majors
  included, because Dependabot does not support `semver-major-days` for that ecosystem.
- **Major updates are never grouped.** Every group in `dependabot.yml`, security groups
  included, sets `update-types: [minor, patch]`, so each major arrives in a PR of its own.
  Keep that on any group you add: without it the group absorbs majors, and a breaking upgrade is
  then reviewed, and on `web/` deployed, alongside unrelated changes.
- **Some packages are kept out of groups, or together in one, on purpose.** `vue` shares the
  `astro-vue` group with `@vitejs/plugin-vue`, `vue-tsc` and `@vue/*`, which must move with it.
  `actionlint-py` and `ruff` get PRs of their own: an `actionlint-py` bump also needs the
  `build-constraint-dependencies` in `pyproject.toml` regenerated by hand (see the comment
  there), and a `ruff` 0.x minor can change lint results.
- **Pin third-party actions to a full commit SHA with a version comment**
  (`uses: owner/action@<sha> # vX.Y.Z`). Dependabot updates the SHA and the comment together.
  `actions/*` stay on major tags. Follow the same rule in a new workflow, and resolve the SHA
  from the action's own repository, dereferencing annotated tags to the commit they point at.
- **Workflows triggered by Dependabot get no secrets and a read-only `GITHUB_TOKEN`.** `ci.yml`
  needs neither, which is why Dependabot PRs get the same checks as anyone else's. Keep it that
  way.
- **A Dependabot PR that touches `web/` deploys on merge,** like any other change there, so
  review it as a change to the site and let the `web` job (test, typecheck, build) finish first.
- **`npm audit` in `web/` is the quick local check.** `npm audit fix` without `--force` stays
  within the semver ranges in `package.json`. Anything it leaves needs a major upgrade and gets
  its own change.
- **Check uv alerts on transitive packages by hand.** Version updates bump only the direct
  dependencies in `pyproject.toml`, so `certifi`, `urllib3`, `idna` and the rest of `uv.lock`
  never move on their own. When the alerts were first turned on (November 2026), Dependabot opened
  security PRs for npm but none for the 19 uv alerts. An alert with no PR beside it is fixed with
  `uv lock --upgrade-package <name>`, which leaves `pyproject.toml` alone.

### Upgrading by hand

When Dependabot version PRs pile up, one upgrade pass on a branch clears them faster than
reviewing each one. Once it merges, Dependabot closes the PRs the new lockfiles cover. Apply the
same 7-day cooldown on the command line, and leave majors to their own PRs:

```bash
# Python: preview first, then hold back each major the preview shows (here duckdb 2, rich 15).
uv lock --upgrade --exclude-newer "7 days" --dry-run
uv lock --upgrade --exclude-newer "7 days" -P 'duckdb<2' -P 'rich<15'
uv lock   # drop the cooldown that the previous command recorded in uv.lock

# npm: name the packages to update; see `npm outdated` and the open Dependabot PRs.
cd web && npm update --min-release-age=7 @vue/test-utils
```

- **The cooldown is a flag, not configuration, on purpose.** `exclude-newer` under `[tool.uv]`
  and `min-release-age` in `web/.npmrc` would apply it to every resolve, including the security
  fixes that are meant to skip it.
- **The final plain `uv lock` is required.** uv records `--exclude-newer` in `uv.lock` as
  `exclude-newer-span`. Any later lock without the flag then treats the file as stale, and
  `uv lock --check` fails. The plain `uv lock` removes it and leaves every version alone.
- **`-P 'pkg<N'` holds a package below N.** The ranges in `pyproject.toml` are open-ended, so
  `--upgrade` alone takes every major. Hold `ruff` (`-P 'ruff==<current>'`) and `actionlint-py`
  the same way when they need commits of their own (see `dependabot.yml`).
- **Never run a bare `npm update --min-release-age=7`.** It re-resolves the whole tree under the
  cooldown. It fails when a direct dependency's floor in `package.json` is newer than the cooldown
  (common right after a security bump). Exempt that package and it *downgrades* whatever the
  lockfile already holds at a recent version, which can undo a security fix. Naming packages
  re-resolves only their subtrees. An exact pin, such as `@playwright/test`, has to be edited in
  `package.json` instead.

## Repository history was rewritten on 2026-09-01

Every commit was rewritten to remove an internal Babel URL that had been the hardcoded default
since the initial commit. Consequences a future contributor will trip over:

- **A clone taken before that date has divergent history.** Every SHA changed except `gh-pages`.
  Re-clone; do not try to merge or rebase the old history back together.
- **PRs #1, #4, #6, #7 and #11 are dead.** GitHub refuses to reopen a PR whose original head
  commits no longer exist, so they were recreated as #20-#24 (#20 has since merged; the rest are
  still open). Old PR links and commit SHAs in issue comments point at nothing.
- **The rule in [Configuration](#configuration) is now enforced by a test.**
  `TestCommittedConfigTemplate` (`tests/test_cli.py`) fails if a non-public host appears in
  `env.default`. The URL leaked in the first place because it was a default in source rather than
  configuration, so do not weaken that test to accommodate a convenient default.

## File Locations

- Source code: `src/babel_explorer/`
- Tests: `tests/`
- Test CURIEs: `tests/data/valid_curies.txt`
- Downloaded Babel files: `<BABEL_LOCAL_DIR>/duckdb/*.parquet` (default `data/duckdb/`)
- Scratch space: `data/` (gitignored) is also free for agents to use for any purpose, especially
  output a later job could reuse. Not `data/test`, which every integration run deletes, and not for
  `web/` output, which stays inside that npm project (`web/reports/`, also gitignored)
- DuckDB query spill: `<BABEL_LOCAL_DIR>/duckdb-spill/` (default `data/duckdb-spill/`)
- Viewer browser assets: `src/babel_explorer/web/`
- Endpoint configuration: `.env` (gitignored), template in `env.default`
- Entry point: `src/babel_explorer/cli.py`
- Astro/Vue site: `web/` (pages in `web/src/pages/`, components in `web/src/components/`)
- Shared deployment URLs for the web frontend: `config/translator-endpoints.json`
- Recorded API responses shared by Python and TypeScript tests: `tests/fixtures/`
