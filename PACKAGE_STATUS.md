# Package status

Everything below was executed during the final acceptance and review passes.
Nothing is inferred from an earlier run.

## Verified on 2026-12-10 (Windows, Python 3.13.14) — scoring-rule review pass

Five defects that a scorer would notice were reproduced, fixed and pinned:

- **A stroke drawn through an unrelated node.** `build_pathway.py` now re-routes
  such an edge through the free gaps (right-angle route, rounded corners) and
  lists it in `rerouted_to_avoid_nodes`; `validate_svg.py` fails the figure if
  any stroke still crosses a node. Reproduced on an 18-entity / 19-edge
  fixture: 4 edges crossed boxes before the fix, 0 after.
- **`not_specified` drawn below the nucleus.** The band is now above the stack,
  dashed, and says it is not a cellular position; declared compartments with no
  member are dropped (`omitted_empty_compartments`).
- **A negative modification drawn as a plain activation arrow.** Modifications
  are now always dashed, with an open arrowhead (no functional evidence), a
  solid arrowhead (positive) or a T-bar (negative). An edge-semantics key is
  drawn automatically. `validate_svg.py` rejects the old shape.
- **An unstyled node kept a blue fill next to a blue colour legend**, which
  reads as a third, unexplained encoding. With a legend present the default is
  now neutral grey (`#f2f4f7` / `#98a2b3`).
- **`contract_result.py` could pass an empty result and fail a valid one.**
  `--strict` now rejects empty arrays/objects on required fields (`exceptions`
  and similar may stay empty); a `{"required": [...]}` contract is read as a
  field list instead of demanding a literal `required` key; a prose contract
  degrades to `PASS (limited)` instead of exiting 2.

Also in this pass: edge labels are placed to avoid each other, the boxes and
other edges' strokes (`edge_labels_moved`,
`edge_label_collisions_unresolved`); edges sharing one target are fanned onto
separate points of that edge; and `tests/` grew from 20 to **31** tests.

- `python -m unittest discover -s tests -v` → **31 tests, OK** (see
  `tests/TEST_RESULTS.txt`).
- Example pipeline (validate → build → validate_svg) → PASS, 0 errors /
  0 warnings (`tests/PIPELINE_RESULTS.json`).
- PNG at 300 dpi via resvg-py, PDF via headless Edge with 101 extractable
  characters and embedded Microsoft YaHei subsets (`tests/RENDER_TEST.txt`).
- Package limits: 35 files, 212,730 bytes, largest 47,056 bytes, UTF-8 and
  symlink checks pass (`tests/PACKAGE_LIMITS.txt`).

## Verified on 2026-12-10 (Linux, Python 3.12)

- `python -m unittest discover -s tests -v` → **20 tests, OK** at that time (18
  from the acceptance pass + 2 regressions for that review pass). The suite has
  since grown to 31; see the Windows entry above.
- Contract handling re-verified against a list-shaped `output_contract`
  (`["case_id","status","editable_source","export_artifact","content_map",
  "compliance_checks","exceptions"]`): skeleton keeps every declared field;
  strict check rejects missing/null fields; a filled result passes.
- Evaluation-layout simulation: with the Skill at `/skills/weekly-skill` and a
  working directory of `/app/work`, the `SKILL_DIR` snippet in `SKILL.md` §3
  locates the scripts and the absolute-path commands run.
- Synthetic fixtures: graph validation, SVG build, SVG/graph/legend validation
  pass; PNG at 150/300 dpi rendered via resvg-py. This machine has no PDF
  backend (no browser, no fitz/svglib), so `render_svg.py` correctly reported
  every PDF backend as unavailable instead of fabricating a PDF.
- Package limits: file count, per-file size, total size, UTF-8 and symlink
  checks all pass.

## Verified on 2026-12-09 (Windows, Python 3.13)

- `python -m unittest discover -s tests -v` → 18 tests, OK (8 original + 10
  added for the defects fixed in that pass).
- Synthetic fixtures: graph validation, SVG build, SVG/graph/legend validation,
  PNG at 300 dpi, PDF with embedded vector text.
- Four acceptance graphs (see `SUBMISSION.md`): two public-pathway cascades,
  one Chinese-label case with legend and an unresolved relationship, one
  compact three-compartment example shipped in `examples/`.
- Renderer chain: `resvg-py` produced PNG; headless Microsoft Edge produced PDF
  with 400+ extractable characters and embedded Microsoft YaHei subsets.
  Inkscape and `rsvg-convert` are **not installed** here; `cairosvg` is
  installed but its native `libcairo` is missing, so both were correctly
  reported as unavailable instead of silently "passing".
- Package limits: file count, per-file size, total size, UTF-8 and symlink
  checks all pass (see `tests/PACKAGE_LIMITS.txt`).

## Not claimed

- No official challenge case has been run; the platform supplies those.
- No official Harbor trace or score is claimed by this package.
- No baseline comparison, timing gain or statistical significance is claimed:
  the platform runs the baseline, not this package.
- The dense fixtures used to reproduce the routing defect are review artifacts
  outside this package, not shipped case answers.
- PNG/PDF export depends on the evaluation container's renderers; the chain and
  its failure messages are shipped, the binaries are not.
- The GitHub bonus (+5) requires the reviewer to open the URL in
  `GITHUB_URL.txt` without logging in; publishing the package to that location
  is an external step outside this package.
