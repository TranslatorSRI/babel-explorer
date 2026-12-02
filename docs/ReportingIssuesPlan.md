# Plan: reporting problems to Babel from Babel Explorer

**This is a plan, not a description of the code.** Nothing in it is built yet. As each phase
lands, its section here should be replaced by documentation of what was built (in `web/README.md`,
`AGENTS.md` or a `docs/` file of its own), and this file deleted once the last phase is done or
dropped.

## Goal

Babel Explorer shows what NodeNorm and NameRes return on every tier. Babel's issue tracker accepts
**BabelTests**: assertions embedded in an issue body that
[babel-validation](https://github.com/TranslatorSRI/babel-validation) runs daily against every
tier. Today nothing connects the two. The aim is three loops that feed each other:

1. **A person reports.** Someone sees something odd in Translator, confirms in Babel Explorer that
   it happens on every tier, and files a Babel issue that says what they expected, with a
   BabelTest that Babel Explorer wrote for them.
2. **An agent reports.** A complaint reaches a Babel maintainer directly, and a coding agent files
   the issue with a BabelTest and a Babel Explorer link, so anyone can look at the same query.
3. **History closes the loop.** Babel Explorer links to Babel Validation's results for a test, and
   Babel Validation links back to the live query, so a reader sees both what is happening now and
   what happened before.

## What exists today

Read from this repository at `763eae4`, Babel at `2f103210`, babel-validation at `4b000f1`,
NodeNormalizationAPI at `a56d70c`, and the live services on 2026-12-01 and 2026-12-02.

### Babel Explorer

- **No issue hooks.** There is no report button, issue link or BabelTest code anywhere.
- **Every tool keeps its whole state in the URL fragment**: `web/src/lib/url-state.ts`
  (NodeNorm), `nameres-url-state.ts` and `autocomplete-url-state.ts`. Older `?curie=` and
  `?term=` links are still read when there is no fragment.
- **Two things are already close to a test assertion**: NameRes's `[[CURIE]]` annotations with
  the "Fail if in top" threshold (`validateExpectedCuries`, `web/src/lib/nameres-api.ts`), and
  Autocomplete's `expected=` CURIEs.
- **The JSON downloads are not machine-checkable.** Both payloads are built inline in
  `NodeNormApp.vue` and `NameResApp.vue`, key results by display name ("NodeNorm Production")
  rather than environment key or URL, and omit the options that were used.
- **The site never shows a tier's Babel version.** Only the CLI reads NodeNorm's `/status`.
- [#76](https://github.com/TranslatorSRI/babel-explorer/issues/76) asks for an agent-readable
  guide to building links, published as `llms.txt`. The checklist in
  [#9](https://github.com/TranslatorSRI/babel-explorer/issues/9) includes a BabelTests dashboard
  that can "test them against any endpoints".

### A link cannot return JSON by itself

The site is static (GitHub Pages) and the state is in the fragment, which a browser never sends
to a server. So no change to a Babel Explorer link makes `curl` return JSON. What does work:

- **The fragment's parameter names mirror the API's** (`curie`, `conflate`,
  `drug_chemical_conflate`, `description`, `include_taxa`; NameRes's `term` becomes `string`), so
  a link translates mechanically into one API call per `target`.
- **The API call writes out both conflation flags, as Babel Explorer's own requests do**
  (`buildNodeNormUrl`, `web/src/lib/nodenorm-api.ts`). A link leaves out any option that is at
  Babel Explorer's default, and both conflations are on by default here, so the rewrite states
  them and the call returns what the page shows.
- **NodeNorm is meant to apply both conflations by default, and two defaults do not yet.** Both
  are bugs tracked upstream, not something this design works around. The Elasticsearch service
  leaves DrugChemical conflation off on GET and POST
  ([NodeNormalizationAPI#63](https://github.com/biothings/NodeNormalizationAPI/issues/63)), and
  the Redis service leaves it off on POST
  ([NodeNormalization#398](https://github.com/NCATSTranslator/NodeNormalization/issues/398)).

### BabelTests

Defined by babel-validation's parser
(`src/babel_validation/sources/github/github_issues_test_cases.py`) and assertion handlers
(`src/babel_validation/assertions/`), and described for reporters in Babel's `docs/Triage.md`.
The [generated assertion list](https://github.com/TranslatorSRI/babel-validation/blob/main/src/babel_validation/assertions/README.md)
is the authority; [the reference below](#babeltest-reference-for-a-generator) records what a
generator needs.

- **A mistake is expensive.** An assertion name the harness does not know fails the whole daily
  run, not just that issue.
- **Only the issue body is read.** Tests in a comment never run, although Babel's
  `docs/Triage.md` says "descriptions or comments".
- **A complete marker runs wherever it appears**, inside backticks and quotes included. Issues
  in this repository are scanned too (`tests/targets.ini` lists `TranslatorSRI/babel-explorer`).
- **Results are per issue.** An open issue is expected to fail; when all its assertions pass it
  is reported as a failure, which is the signal to close it. A closed issue must pass.
- **NodeNorm assertions run with GeneProtein conflation on and DrugChemical off today, and are
  to run with both on.** babel-validation POSTs with no flags (`services/nodenorm.py`), so it
  gets the POST default, which is itself a bug (see
  [the two NodeNorm issues](#proposed-changes-elsewhere)).
  [babel-validation#218](https://github.com/TranslatorSRI/babel-validation/issues/218) has it
  send both conflations on, which is also Babel Explorer's default. What a BabelTest cannot
  express changes with it:
  - until #218, two identifiers that share a row in Babel Explorer may be joined only by
    DrugChemical conflation, and no BabelTest can say so;
  - after #218, a BabelTest cannot ask about a clique without conflation.

  Either gap is closed by a per-test `conflations=` option
  ([babel-validation#169](https://github.com/TranslatorSRI/babel-validation/issues/169)).

### Babel's issue forms

`.github/ISSUE_TEMPLATE/` holds YAML issue forms, and blank issues are enabled.

| Form | Required fields | `babeltest` placeholder uses |
|---|---|---|
| `identifiers-should-be-merged.yml` | `curies` | `ResolvesWith` |
| `identifiers-should-be-split.yml` | `curie_to_split`, `curies_split_from` | `DoesNotResolveWith` |
| `bad-preferred-name.yml` | `curie`, `current_preferred_name`, `correct_preferred_name` | `HasLabel` |
| `wrong-biolink-type.yml` | `curie`, `current_biolink_type`, `correct_biolink_type` | `ResolvesWithType` |

- GitHub prefills a form's text fields from URL query parameters named after each field's `id`
  (`issues/new?template=…&title=…&curies=…`). Whether a dropdown such as `priority` prefills, and
  the longest URL GitHub accepts, need checking by hand in Phase 2.
- The `babeltest` field has `render: text`, so GitHub wraps it in a `text` fence. One-line wiki
  markers still match there; a YAML block would be nested inside that fence and not match. A
  YAML block belongs in `notes` or in a blank issue's body.
- A form applies its labels whoever files the issue. Labels in a blank-issue URL are a weaker
  route, since GitHub lets only people with triage rights set labels.
- The split and Biolink-type forms apply labels (`identifiers should be split`,
  `wrong biolink type`) that the repository lacked until 2026-12-02, so issues filed through
  them before then carry neither.

### Babel Validation

- **One stable link per issue**:
  `https://translatorsri.github.io/babel-validation/results/?test=` followed by the URL-encoded
  result key `github_issues/test_github_issues.py::test_github_issue[NCATSTranslator/Babel#1171]`.
- **`data/report.json`** holds the latest outcome per issue per tier, and is readable
  cross-origin. `data/history.jsonl` holds only per-tier totals for each run.
- **No per-test history, no index from CURIE to tests, and no parameters on `/history/`.** An
  open issue's failure messages are not published.
- **It already links into Babel Explorer** (`explorerLink` in `website/src/reportData.js`), with
  the older `?curie=…&target=…` and `?term=label [[CURIE]]&target=…` forms and its own target
  names. Those match Babel Explorer's keys except `ci-nameres-es`, which Babel Explorer calls
  `es_ci` and currently ignores with a warning.
- **Checking a draft** has no command yet
  ([babel-validation#172](https://github.com/TranslatorSRI/babel-validation/issues/172)); its
  README shows a Python snippet using `parse_babel_tests` and `run_assertions`.

## Design

Five phases, each a pull request or two. Phases 1 and 2 are the ones worth doing right away:
Phase 1 serves the agent loop with no UI work, and Phase 2 serves the person loop.

### Phase 1: agent guide and link contract

Closes #76. No change to what a visitor sees.

- **Three published files** in `web/public/`, so they deploy with the site and an agent in
  another repository can fetch them without cloning this one:
  - `llms.txt`: what Babel Explorer is, and where the two guides are.
  - `agents/links.md`: for each tool, the fragment grammar, every parameter and its default,
    the valid `target` keys, encoding, and which older forms still load. Then the **link to
    JSON** recipe: the API call each `target` stands for, with both conflation flags written
    out.
  - `agents/filing-babel-issues.md`: how to write a Babel issue that carries a BabelTest.
    Choose the assertion from babel-validation's generated list (linked, never copied). Put a
    `babel_tests:` YAML block in the issue body with every string quoted. Never write a complete
    marker in prose. Check the draft with babel-validation. Expect an open issue's tests to fail
    on the affected tiers. Include the Babel Explorer link, and after filing, the Babel
    Validation results link for the issue.
- **`endpoints.json` at the site root**, served by an Astro endpoint that imports
  `config/translator-endpoints.json`, so an agent can map a `target` key to a base URL and the
  published copy cannot drift from the configuration.
- **Tests that keep the guides true.** A Vitest test extracts every example link from the
  guides, runs it through the matching parser and checks the parsed state; each link-to-API
  example is checked against `buildNodeNormUrl` and `buildLookupUrl`. This needs
  `readQueryState`, `readNameResQueryState` and `readAutocompleteQueryState` to take a URL
  argument instead of reading only `window.location`.
- **The links Babel Validation emits become a tested contract**: both older query-string forms,
  plus `ci-nameres-es` as an alias for `es_ci` in `resolveTarget` (`web/src/lib/instances.ts`).
- **Machine-checkable downloads.** Move both export payloads into `web/src/lib/export.ts`, with
  tests. Key results by environment key and URL, and add the options, the share link, a schema
  version and the time of the query.
- **`AGENTS.md`** points at the guides, and warns that issues in this repository are scanned for
  BabelTests.

### Phase 2: "Report a problem" on the NodeNorm tool

- **`web/src/lib/babel-tests.ts`**: the assertion registry (names, parameter counts, which
  parameters are CURIEs, the limits), recorded with the babel-validation commit it was copied
  from. Functions: `validate`, `toYaml` (every string double-quoted), `toWikiLines`, `parse`,
  and `evaluate` for the six NodeNorm assertions against a NodeNorm response.
- **`web/src/lib/issue-draft.ts`**: one `IssueDraft` (kind, title, fields, assertions, evidence)
  rendered three ways: a prefilled issue-form URL, a blank-issue URL, and Markdown to copy when
  the URL would be too long or the reporter wants to paste it elsewhere.
- **`web/src/components/shared/ReportDialog.vue`**, opened from the place the problem shows:

  | Opened from | Report | Assertion | Filed with |
  |---|---|---|---|
  | an equivalent-identifier row | does not belong in this clique | `DoesNotResolveWith` | split form |
  | two or more queried rows | these are the same thing | `ResolvesWith` | merge form |
  | the preferred label | the label is wrong | `HasLabel` | preferred-name form |
  | a type badge | the Biolink type is wrong | `ResolvesWithType` | Biolink-type form |
  | a "Not found" cell | this should normalize | `Resolves` | blank issue |

  The entry points go in `ComparisonView.vue`, `CurieDetailPanel.vue` and
  `EquivalentIdTable.vue` (all under `web/src/components/nodenorm/`).
- **The dialog checks before it offers an issue.** It runs the drafted assertion on every
  primary tier with the conflation settings babel-validation uses, written out as flags so a
  change to a server's default cannot alter the check, and shows pass or fail per tier beside that
  tier's Babel version (NodeNorm `/status`, which allows cross-origin reads; the fetch goes in
  `nodenorm-api.ts`). It says so plainly when:
  - the result on the page differs from the result under babel-validation's settings, so no
    BabelTest can cover the report yet and the issue is drafted without one (today, identifiers
    joined only by DrugChemical conflation; after babel-validation#218, a report made with a
    conflation turned off);
  - the assertion already passes on every tier, so there is nothing to report;
  - it passes on a newer Babel and fails on an older one, so the fix exists and is not yet
    deployed.
- **The drafted issue carries** the BabelTest, the Babel Explorer link, the per-tier table with
  Babel versions, and the date.
- **Nothing is submitted for the reporter.** The dialog opens GitHub's new-issue page with the
  fields filled in, or copies the text. The reporter reads it and presses the button.

### Phase 3: a BabelTests page

A fourth tool at `/babeltests/`. Paste a `babel_tests:` block, or open
`#issue=NCATSTranslator/Babel%23N` to load an issue's tests through GitHub's public API, and run
them live in the browser against any tiers with the Phase 2 evaluator. Each assertion links to the
NodeNorm or NameRes view of the same identifiers, and each issue links to its Babel Validation
results. Results download as JSON.

This is the link an agent puts in an issue, the page Babel Validation links to from an issue row,
and the first piece of the dashboard in #9.

### Phase 4: NameRes and Autocomplete reports

`SearchByName` drafted from a NameRes row or an `[[CURIE]]` expectation, and
`ShouldNotHaveSynonym` once the tools show synonyms. Babel's `docs/NewIssue.md` sends ranking
problems to NameResolution and clique content to Babel, so the dialog picks the repository from
the kind of report.

### Phase 5: links into Babel Validation

Babel Explorer can link to an issue's results today. Linking from a CURIE or an assertion to its
history needs changes in babel-validation first; see
[Proposed changes elsewhere](#proposed-changes-elsewhere).

## Decisions for review

1. **Should links be API URLs first?** The reverse of the Phase 1 recipe: the canonical link
   points at an API, which returns JSON to a program and forwards a browser to Babel Explorer.
   Then one URL serves both readers and nothing has to be translated.
   - *On NodeNorm and NameRes themselves*: the API would redirect a browser to
     `…/babel-explorer/nodenorm/#curie=…&target=<its own URL>`, which Babel Explorer already
     accepts as a custom target. It needs a release of each service on every tier, and one API
     URL names one tier, where the point of a Babel Explorer link is the comparison across tiers.
   - *On Babel Explorer's own server (#9)*: `/api/nodenorm?curie=…&target=dev&target=prod` could
     return the combined JSON of the Phase 1 export, or redirect a browser to the static page.
     This keeps the multi-tier link, and needs the server to exist and be hosted.
   - *The risk either way* is deciding who is a browser. `curl` sends `Accept: */*` and gets
     JSON, but many agents' fetch tools send a browser's `Accept` header and would be forwarded
     to a page that needs JavaScript. An explicit switch (a `format=` parameter or a `.json`
     path) is more predictable than negotiation alone. A browser opening a raw API URL also gets
     JSON today, and Babel Explorer's own "raw API response" links rely on that.
   - *Proposed*: do not hold Phase 1 for this. When the server in #9 exists, make its URLs the
     canonical link form and keep fragment links working.
2. **Evaluate assertions in the browser?** Phase 2 runs a second implementation of
   babel-validation's assertion semantics, in TypeScript. It can drift. The alternative is to
   draft text only and leave all checking to babel-validation, which loses the per-tier check in
   the dialog, the reason a reporter would trust the draft. Proposed: evaluate in the browser,
   and guard against drift with conformance cases shared with babel-validation (see below).
3. **Issue forms or one blank-issue body?** Proposed: forms where one exists, since they apply
   labels for reporters who cannot, and a blank issue otherwise.
4. **Where the agent guides live.** Proposed: `web/public/`, so the published copy is the source.
5. **The order of Phases 3 and 4.**

## Deferred

- **Filing issues for signed-in users.** GitHub sign-in from a static site needs a server to
  exchange the token, so this waits for the server in #9. A review queue (a private repository or
  a form that a maintainer triages before posting) is the alternative, and also needs somewhere
  to run.
- **A `format=json` mode on the pages, or a CLI command that takes a link.** The Phase 1 recipe
  covers agents, and checking a BabelTest belongs to babel-validation (its #172).

## BabelTest reference for a generator

From babel-validation at `4b000f1`. Re-read the handlers before relying on this.

**YAML form**, the one to generate:

````markdown
```yaml
babel_tests:
  DoesNotResolveWith:
    - ["MONDO:0005594", "MESH:D002921"]
  ResolvesWith:
    - ["MESH:D002921", "HP:0100699"]
```
````

- The fence tag is lowercase `yaml`, `babel_tests:` is the first line inside it with nothing
  after it, and the block ends at the first closing fence.
- Each assertion name maps to a list of parameter lists. A bare string is a list of one.
- Every value must be a YAML string. The harness reads YAML 1.1, where an unquoted `no`, `on`
  or `1.5` is not a string, so quote everything. No anchors, aliases, merge keys, duplicate keys
  or nulls.
- Use each assertion name once per block.

**Wiki form**, for an issue form's `babeltest` field: `{{BabelTest|Name|param|param}}` on one
line. A parameter cannot contain `|` or `}}`.

**Assertions.** Names are matched without regard to case.

| Name | Service | Parameters | Passes when |
|---|---|---|---|
| `Resolves` | NodeNorm | one or more CURIEs | every CURIE normalizes |
| `DoesNotResolve` | NodeNorm | one or more | none normalizes |
| `ResolvesWith` | NodeNorm | two or more CURIEs | all normalize to the same preferred identifier |
| `DoesNotResolveWith` | NodeNorm | two or more CURIEs | all normalize, and not all to the same identifier |
| `HasLabel` | NodeNorm | CURIE, label | the preferred label equals the label exactly |
| `ResolvesWithType` | NodeNorm | Biolink type, then CURIEs | each CURIE's types include that type |
| `SearchByName` | NameRes | query, CURIE | the CURIE's clique is in the top 5 results for the query |
| `ShouldNotHaveSynonym` | NameRes | CURIE, then synonyms | none of the synonyms is on the clique |
| `Needed` | both | none | never; a reminder that a test is owed |

- **Limits**: a parameter is at most 1,000 characters, printable and not empty. An issue holds
  at most 100 assertions, 1,000 parameter lists and 1,000 parameters, in a body of at most
  65,536 characters.
- **A CURIE** must match `^[A-Za-z][A-Za-z0-9._-]*:\S+$`.
- **Assert the state the fix should produce**, and add `Resolves` or `ResolvesWith` guards for
  what the fix must not break. A split asserts `DoesNotResolveWith` across the wrong merge and
  `ResolvesWith` within each correct half.
- **Do not generate** names that are only proposed or on an unmerged branch
  (`SearchByNameTopResult`, `DoesNotSearchByName`, `HasPreferredName`).

## Proposed changes elsewhere

Each is one issue or small pull request for its repository's maintainers to accept or decline.
None is filed unless a link says so.

**babel-validation**

- Publish the assertion registry as JSON beside the generated README, and a set of conformance
  cases (assertion, recorded NodeNorm response, expected result), so Babel Explorer's copy of
  the semantics is tested against the original: [#209](https://github.com/TranslatorSRI/babel-validation/issues/209).
- Accept a short `?issue=org/repo%23N` on `/results/`, so a link does not depend on the pytest
  node ID: [#210](https://github.com/TranslatorSRI/babel-validation/issues/210).
- Publish an index from CURIE to the tests that mention it: [#211](https://github.com/TranslatorSRI/babel-validation/issues/211). Per-test history
  is best settled in [#183](https://github.com/TranslatorSRI/babel-validation/issues/183), which changes result keys.
- Add Babel Explorer links to issue rows, and write them in the fragment form: [#212](https://github.com/TranslatorSRI/babel-validation/issues/212).
- Two examples in the generated assertion list fail on every tier. The `HasLabel` one expects
  `aspirin` for `CHEBI:15365`, whose label is "Acetylsalicylic acid", and the `ResolvesWith` one
  pairs it with `PUBCHEM.COMPOUND:1`, which is another compound: [#213](https://github.com/TranslatorSRI/babel-validation/issues/213).
- Run NodeNorm assertions with both conflations on, stated in the request, as NodeNorm is meant
  to default: [#218](https://github.com/TranslatorSRI/babel-validation/issues/218), on the
  `Critical` milestone. Two open Babel issues' tests change outcome when it lands.

**Babel**

- `docs/Triage.md` says tests may go in "issue descriptions or comments"; only descriptions are
  read. `docs/README.md` describes a two-part `Triage.md` that has since been split into
  `NewIssue.md` and `Triage.md`. Both are corrected in
  [Babel#1319](https://github.com/NCATSTranslator/Babel/pull/1319).
- The `identifiers should be split` and `wrong biolink type` labels that two forms apply did
  not exist. They were created on 2026-12-02.

**NodeNormalization**

- NodeNorm is meant to apply both GeneProtein and DrugChemical conflation by default.
  `get_normalized_nodes` leaves DrugChemical conflation off by default in two places:
  - the Elasticsearch service, on GET and POST:
    [NodeNormalizationAPI#63](https://github.com/biothings/NodeNormalizationAPI/issues/63),
    filed on 2026-12-02 with the counts from all five deployments;
  - the Redis service, on POST only:
    [NodeNormalization#398](https://github.com/NCATSTranslator/NodeNormalization/issues/398).

**This repository**

- [#41](https://github.com/TranslatorSRI/babel-explorer/issues/41) was already implemented
  (`8312c62`) and has been closed.
