# Development log

## 2026-12-10 (evening) — scoring-rule review pass, Windows / Python 3.13.14

Ran the package against realistic inputs (an 18-entity / 19-edge four-compartment
cascade, a 10-entity receptor-to-nucleus cascade, and a variant with an
unlocalized ligand) instead of only the two-node fixture, and fixed five defects
that would cost marks under the published rubric. Each has a regression in
`tests/test_routing_and_semantics.py`; the suite went from 20 to 31 tests.

1. **An edge was drawn straight through unrelated nodes.** At 10 entities,
   `EGFR→SOS` cut through `GRB2`; at 18 entities four edges did, one of them
   through four boxes. Root cause: endpoints are computed on a centre-to-centre
   ray, and the layered grid guarantees nodes sit between the columns. Fixed
   with a gap-based orthogonal router (`free_corridors`, `route_clear`,
   `rounded_polyline`) that is only invoked when the direct curve intersects a
   third box, plus `rerouted_to_avoid_nodes` / `still_crossing_nodes` in the
   report. `validate_svg.py` now treats a crossing stroke as an error (the same
   check applied to the pre-fix SVG reports exactly the four edges above).
2. **`not_specified` was stacked below the nucleus**, so an unlocalized
   extracellular ligand read as the most downstream entity, and an unused
   declared compartment was still drawn as an empty band. The band is now above
   the stack, dashed, labelled as not a cellular position; empty declared
   bands are dropped and listed.
3. **A negative modification was drawn as a plain activation arrow.**
   `validate_svg.py` even required an arrowhead for `dephosphorylation` /
   `ubiquitination`, which locked the conflation in. Modifications are now
   always dashed with an open arrowhead, upgraded to a solid arrow only for an
   evidenced positive effect and to a T-bar for an evidenced negative one; an
   edge-semantics key is drawn with only the classes used. The validator
   enforces the new contract and rejects the old one.
4. **`contract_result.py` both false-passed and false-failed.** `--strict`
   accepted `exports: []` / `checks: {}`; a `{"required": [...]}` contract was
   parsed as field names, so a correct `result.json` failed with "missing
   contract field: required"; a prose contract aborted with exit 2. Now: empty
   required containers are rejected (`exceptions` and similar may stay empty),
   `required`-list becomes its own contract shape, and prose degrades to a
   documented `PASS (limited)` that says only `case_id` was verified.

5. **An unstyled node stayed pale blue beside a blue colour legend**, so the
   picture contained a third colour the legend never explained; the validator's
   whitelist hid it. With a legend present the default fill is now neutral grey
   and the validator only excuses that neutral value (plus "no fill").

Additionally: edge labels are placed with deterministic collision avoidance
against each other, the boxes and other edges' strokes; edges sharing a target
are fanned onto different points of that edge so an arrowhead and a T-bar no
longer coincide; and the shipped example SVG/reports were regenerated from the
current code.

## 2026-12-10 — review pass against the challenge rules (author: hdciabichb)

Reviewed the package as a scorer would, against the official challenge text and
the realistic example contract shapes. Verified on Linux (Python 3.12): 20/20
unit tests, full validate → build → validate → render pipeline, package limits.

Three defects found and fixed, each with a regression:

1. **`contract_result.py` did not understand a bare field-name list as an
   `output_contract`** (`["case_id", "status", ...]`). The skeleton then
   contained only `case_id`, and a `result.json` missing every declared field
   still passed `check --strict`. Added the `field-name-list` shape: each
   declared name becomes a skeleton key (null) and the checker requires it to
   be present and non-null in strict mode. Regression: `test_list_shaped_contract_fields_are_kept`.
2. **Runtime script paths were relative** (`python scripts/...`), but the
   working directory at evaluation time is `/app/work` while the Skill is
   installed at `/skills/weekly-skill`, so every command failed as written.
   `SKILL.md` §3 now locates the Skill directory once (`SKILL_DIR`, with
   `/app/submission` and a `find` fallback) and all command examples use
   absolute paths and a `PY` interpreter variable. Verified by simulating the
   evaluation layout.
3. **CJK labels could vanish under cairo-based renderers.** Cairo resolves only
   the first available family of a font stack, and the stack started with
   DejaVu Sans (no CJK glyphs). `build_pathway.py` now selects a CJK-first
   stack per text run when the text contains CJK characters. Regression:
   `test_cjk_labels_use_cjk_first_font_stack`.

Also added: `GITHUB_URL.txt` at the package root (required for the optional
GitHub bonus; see §4.2 of the challenge text), a `check_package.py` warning when
that file is absent or a placeholder, and doc updates in `SUBMISSION.md`,
`README.md` and `docs/OUTPUT_CONTRACT_GUIDE.md`.

## 2026-12-09 — acceptance pass and hardening (author: hdciabichb)

Started from the inherited package draft and ran it as a reviewer would. The
draft's design (graph-first, evidence-gated, honest about what is not run) was
kept; nine real defects were reproduced and fixed, each with a regression:

1. **PNG/PDF export failed outright.** `cairosvg` was installed but its native
   `libcairo` was missing, and no Inkscape/rsvg was present, so every export
   died. Replaced the two-backend chain with an ordered chain (resvg-py,
   resvg, cairosvg, Inkscape, rsvg-convert, PyMuPDF, headless Edge/Chrome) that
   reports which backend actually wrote the file and why the others failed.
2. **`--dpi` was silently ignored** by the previous PNG path: a 300 dpi request
   produced the CSS-pixel size. Pixel dimensions are now computed explicitly.
3. **Edge labels collided with compartment names** and with the arrow stroke.
   Labels are now placed from the Bezier midpoint with a normal offset, and
   compartment names moved to the right-hand gutter with a halo.
4. **Compartment stacking order was arbitrary** (first-encounter order), so a
   receptor could be drawn under the nucleus. Bands now follow the declared
   `compartments` order or an explicit integer `order`.
5. **Entity labels were truncated at 25 characters** with no warning. Replaced
   with measured wrapping (CJK-aware), an explicit `…` and a truncation list in
   the build report.
6. **Two relationships between the same pair of nodes were drawn as one line**
   (ubiquitination over inhibition), which visually merges two different
   relations. Parallel edges are now separated and remain anchored on the box
   boundary.
7. **Feedback loops collapsed into a single column**, stacking TP53, MDM2 gene
   and MDM2 protein on top of each other. Layout now removes DFS back edges
   only, ranks the remaining DAG, and draws the feedback edge as an arc over
   the row it must jump.
8. **No legend support at all**, so any colour encoding would have been
   undocumented or contradicted by the figure. Added `legend` entries, rendered
   swatches, and a validation rule that fails when a legend entry is unused or
   an entity colour is missing from the legend. Node text colour now follows
   fill luminance.
9. **The SVG root was written as `ns0:svg`** with a duplicated `xmlns`, which
   some editors treat as a foreign document. The namespace is now registered as
   the default.

Added `scripts/contract_result.py` (contract-shaped `result.json` skeleton and
strict check), `examples/example_compartment_legend.json`, and 10 regression
tests.

Verified: 18/18 unit tests, four acceptance graphs validated and rendered, PNG
at 300 dpi, PDF with embedded text, package limits and UTF-8 clean.

Not done here: no official case was executed, and no score or baseline gain is
claimed.
