# Bio Mechanism and Pathway Skill

Author: **hdciabichb** · 郑州大学第二期 p2 · challenge `challenge-83d4f050`
Public copy: <https://github.com/hdciabichb/q3-bio-mechanism-pathway>

A standalone, evidence-first Skill for creating and editing biological
mechanism / pathway figures. The figure is generated from a validated
intermediate graph, so every drawn node and edge can be traced back to a source
locator, and layout can never invent, reverse or merge a relationship.

## Package contents

| Path | Purpose |
|---|---|
| `SKILL.md` | Agent workflow, scientific rules, validation gates, failure handling |
| `schemas/graph.schema.json` | JSON Schema for the intermediate graph |
| `scripts/validate_graph.py` | Deterministic graph/evidence validation (stdlib only) |
| `scripts/build_pathway.py` | Deterministic, editable SVG generation (stdlib only) |
| `scripts/validate_svg.py` | SVG structure, graph-to-SVG mapping, legend consistency |
| `scripts/render_svg.py` | PNG/PDF export through a real renderer chain + `--check` |
| `scripts/contract_result.py` | Contract-shaped `result.json` skeleton and strict check |
| `scripts/check_package.py` | File count, size, UTF-8 and no-symlink check |
| `templates/relation-checklist-template.md` | Evidence worksheet to fill before drawing |
| `examples/toy_graph.json` | Two-node synthetic fixture used by the tests |
| `examples/example_compartment_legend.json` | Three-compartment example with a colour legend |
| `tests/` | 31 offline unit tests plus recorded run outputs |
| `docs/` | Validation model, output-contract handling, gain protocol |

## Requirements

- Python 3.10+. Graph validation, SVG generation and SVG validation use only
  the standard library.
- PNG/PDF export needs at least one of: `resvg-py`, `resvg`, `cairosvg` (with a
  working libcairo), Inkscape, `rsvg-convert`, PyMuPDF, or a headless
  Edge/Chrome. `--check` additionally uses Pillow and PyMuPDF when present.
- Nothing in the package requires network access at run time.

## Quick start

```bash
python scripts/validate_graph.py examples/toy_graph.json
python scripts/build_pathway.py examples/toy_graph.json --out /tmp/toy.svg --report /tmp/toy_build.json
python scripts/validate_svg.py /tmp/toy.svg --graph examples/toy_graph.json
python scripts/render_svg.py /tmp/toy.svg --png /tmp/toy.png --pdf /tmp/toy.pdf --dpi 300 --check
python -m unittest discover -s tests -v
python scripts/check_package.py .
```

The commands above assume the shell is inside this directory. At evaluation
runtime the Skill is installed at `/skills/weekly-skill` (entry
`/app/submission/SKILL.md`) while the working directory is `/app/work`, so the
agent must locate the Skill directory and call the same scripts by absolute
path; see `SKILL.md` §3 for the exact `SKILL_DIR` snippet. Use `python3` when
`python` is absent.

Both bundled examples are synthetic and labelled as such; they are not official
challenge cases and make no biological claim.

## Graph-first workflow

1. Read the actual challenge inputs and `output_contract`.
2. Build an evidence inventory (source ids, locators, excerpts).
3. Create a graph JSON following `schemas/graph.schema.json`.
4. Run `validate_graph.py`; resolve errors before drawing.
5. Generate SVG with `build_pathway.py`.
6. Run `validate_svg.py --graph`; the legend and every edge marker are checked.
7. Create `result.json` with `contract_result.py skeleton`, fill it from real
   artifacts, then `contract_result.py check --strict`.
8. Render only the formats the case requires and inspect the preview.
9. Record what was run, what was not run, and what remains unresolved.

The scripts do not read papers or infer biology. Evidence extraction and
interpretation remain the agent's responsibility.

## What the layout engine guarantees

- **No stroke through a node.** A connector that would cut through an unrelated
  box is re-routed through the free gaps with right-angle bends, and
  `validate_svg.py` fails the figure if any stroke is still left crossing a node
  (a stroke that vanishes behind a box reads as an edge to that box).
- **Distinguishable edge semantics.** Activation is a solid arrow, inhibition a
  solid T-bar, every modification is dashed (open arrowhead when no functional
  effect is evidenced, solid arrow for a positive effect, T-bar for a negative
  one), binding/association are undirected. An *edge-semantics key* is drawn
  listing only the classes actually used.
- **Declared compartment order.** Bands are stacked in `compartments` order (or
  an explicit integer `order`), never in dictionary order, so a receptor is not
  silently drawn below the nucleus. `not_specified` is a dashed band **above**
  the stack, and declared compartments with no member are not drawn.
- **Feedback arcs.** A relationship that points upstream is drawn as an arc
  over the row it must jump, instead of collapsing the whole loop into one
  column.
- **Parallel edges stay parallel.** Several relationships between the same pair
  of nodes are separated by bowing their control points; edges sharing one
  target are fanned onto different points of that box edge, so an arrowhead and
  a T-bar do not merge.
- **Measured text.** Labels are wrapped by measured width with basic CJK
  line-break rules (no line starts with `）`, no line ends with `（`); overflow is
  reported rather than silently cut.
- **Placed labels.** Edge labels avoid each other, the boxes and other edges'
  strokes; moved and unresolved labels appear in the build report.
- **Contrast-aware ink.** Node text switches to white on dark fills.
- **Print-density report.** Natural print size and the effective label size at
  180 mm are reported, so an over-wide cascade is a visible decision, not a
  surprise at submission.

## Validation limits

- `validate_graph.py` checks structural consistency and required evidence
  fields. It cannot prove that a quoted excerpt supports the interpretation.
- `build_pathway.py` renders only resolved relationships; unresolved ones are
  omitted and listed in the build report.
- `validate_svg.py` checks structure, graph correspondence, marker semantics,
  legend coverage and node-crossing. It does not measure glyph bounding boxes,
  arrow-tip geometry or journal aesthetics.
- `render_svg.py` produces and inspects files; a non-empty PNG is not proof of
  scientific correctness.
- Edge routing is a gap-based orthogonal router: it solves the common case
  (a stroke through a node) rather than a general connector-routing problem, so
  a pathological eleven-column graph can still require `--no-crossing-check`
  and an exception entry in `result.json`.

## Official challenge contract

This package is a Skill resource bundle, not a precomputed answer to the
official cases. Case inputs, the comparison baseline and the official
trajectories are produced by the platform. The official budget is 64 model
requests, 900 seconds and 16384 tokens per response; the case
`output_contract` is authoritative.

## Documentation map

- `docs/VALIDATION.md` — what each gate does and does not prove.
- `docs/OUTPUT_CONTRACT_GUIDE.md` — contract handling with the helper script.
- `docs/GAIN_EVALUATION_PROTOCOL.md` — how to run and report a controlled
  comparison without inventing numbers.
- `SUBMISSION.md` — task, design and verified results for the reviewer.
- `PACKAGE_STATUS.md` — exactly what was run and what was not.
