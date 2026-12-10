---
name: bio-mechanism-pathway
description: >-
  Build or edit evidence-traceable, scientifically accurate and editable
  biological mechanism and pathway figures from supplied source materials.
  Use for entity extraction, interaction semantics, pathway topology,
  subcellular compartments, legend/data encodings, SVG construction,
  source-preserving edits, contract-shaped result.json and figure
  validation/export.
author: hdciabichb
repository: https://github.com/hdciabichb/q3-bio-mechanism-pathway
competition: 郑州大学第二期 p2 / challenge-83d4f050
version: 1.3.0
license: MIT
---

# Biological Mechanism and Pathway Skill

## 1. Mission

Transform supplied biological source material into an accurate, traceable,
editable mechanism or pathway figure.

The workflow is evidence-first:

1. Inspect the actual task, inputs and output contract.
2. Inventory sources and extract entities and interactions.
3. Resolve identity, relation type, direction and regulatory sign.
4. Build a structured graph representation.
5. Validate the graph before drawing.
6. Generate or edit an SVG while preserving graph semantics.
7. Validate the SVG, the legend mapping and actual rendered previews.
8. Write the result using the case's exact output contract.

Do not invent entities, relationships, direction, localization, quantitative
values, experimental outcomes, citations or source locations.

## 2. Non-negotiable scientific rules

- Evidence must exist before an entity or relationship is drawn.
- Do not infer a missing edge merely because it is biologically plausible.
- Do not convert an unclear direction into a dashed or undirected association.
- Do not treat phosphorylation as automatic activation.
- Do not treat ubiquitination as automatic degradation.
- Do not treat binding as automatic activation or inhibition.
- Do not treat correlation, association, participation, dependency and direct
  regulation as interchangeable.
- Do not infer a species, isoform, compartment or molecular state from a
  familiar name alone.
- Styling and layout must not add, remove, reverse or merge biological edges.
  Two relationships between the same pair of nodes must be drawn as two
  distinguishable strokes, never as one coincident line.
- A check that an image is non-empty is not evidence of scientific correctness.
- Unrun checks must be reported as not run, not passed.

## 3. Runtime inputs and locations

Read the actual case files before starting:

- `/input/case.json`
- `task.md`
- all supplied papers, figure legends, tables, supplementary files, datasets
  and existing editable figures;
- `artifacts/figure-workorder.json`, if present;
- `environment/resources.yaml`, if present.

Runtime locations:

- Skill entry: `/app/submission/SKILL.md`
- Installed Skill: `/skills/weekly-skill`
- Working directory: `/app/work`
- Output directory: `/app/output`

The working directory is `/app/work`, not the Skill directory, so every
bundled script must be called by absolute path. Locate the Skill directory
once and reuse the variable in every command:

```bash
SKILL_DIR=/skills/weekly-skill
[ -f "$SKILL_DIR/scripts/build_pathway.py" ] || SKILL_DIR=/app/submission
[ -f "$SKILL_DIR/scripts/build_pathway.py" ] || {
  SKILL_DIR=$(find / -maxdepth 4 -path "*weekly-skill/scripts/build_pathway.py" 2>/dev/null | head -1 | sed 's|/scripts/build_pathway.py||')
}
[ -f "$SKILL_DIR/scripts/build_pathway.py" ] || { echo "bundled scripts not found"; exit 1; }
export SKILL_DIR
PY=python3; command -v python3 >/dev/null 2>&1 || PY=python
```

Then use `"$PY" "$SKILL_DIR/scripts/<name>.py" ...` everywhere. If the Skill
directory cannot be located, do not improvise a replacement pipeline: report
it and fall back to the failure handling in §14.

Determine whether the task is a new figure, an edit to an existing figure, or
a mixed task. If PDF text extraction is incomplete or garbled, inspect the
relevant rendered pages rather than assuming the text layer is complete.

Use only tools actually available in the evaluation environment. Inspect
`environment/resources.yaml`; do not assume a local package, browser or office
application is installed. Probe the renderer before promising an export:

```bash
"$PY" "$SKILL_DIR/scripts/render_svg.py" /app/work/draft.svg --png /tmp/probe.png --dpi 96
```

If it fails, the message lists every backend tried and why it failed; record
that instead of claiming a PNG/PDF exists.

## 4. Output contract

Read `case.json` and inspect the actual shape of `output_contract`.

- Preserve the exact `case_id`.
- Preserve every required field, nesting level, type and allowed enum.
- Do not replace the case contract with this Skill's generic examples.
- Do not insert `"unknown"` into a field that expects a number, object, array
  or boolean.
- Create a valid partial result early, using only contract-valid values.
- Update and revalidate `/app/output/result.json` after major stages.
- Use the contract's status vocabulary. Do not assume that `complete`,
  `partial` or `failed` are valid unless the contract permits them.

`"$SKILL_DIR/scripts/contract_result.py"` (locate `SKILL_DIR` as in §3) does
this deterministically:

```bash
# 1. contract-shaped skeleton with case_id preserved; unknown values stay null
"$PY" "$SKILL_DIR/scripts/contract_result.py" skeleton --case /input/case.json \
  --out /app/output/result.json --notes /app/work/result_todo.md

# 2. before finishing: keys, types, enums, case_id; --strict also rejects
#    leftover nulls/placeholders
"$PY" "$SKILL_DIR/scripts/contract_result.py" check --case /input/case.json \
  --result /app/output/result.json --strict --report /app/work/result_check.json
```

The skeleton contains nulls on purpose. Filling them with guesses is the
failure mode this script exists to prevent.

## 5. Evidence inventory

For every source, record:
- stable source ID;
- actual filename and source type;
- relevant page, section, figure/panel, table, row or paragraph;
- readability/completeness;
- conflicts and limitations.

For every entity and relationship, retain a precise source locator and a short
supporting excerpt. Keep the source wording separate from the normalized
interpretation.

If sources conflict, record both locations and follow the task's stated source
priority. If no priority is given, leave the disputed item unresolved.

Never fabricate DOIs, database IDs, page numbers, figure panels or quotations.

## 6. Entity extraction

Distinguish at least:

- gene;
- RNA/transcript;
- protein;
- protein complex;
- receptor;
- ligand;
- enzyme;
- small molecule/metabolite/drug;
- cell type;
- tissue/organ;
- subcellular compartment;
- biological process;
- phenotype/outcome.

Each entity should retain:
- `entity_id`;
- `label`;
- `entity_type`;
- species, if supported;
- aliases, if supported;
- compartment, if supported;
- source evidence (`source_id`, `locator`, `excerpt`).

Do not collapse a gene, transcript, protein product and protein complex into
one node. Do not merge similar names without evidence. Do not invent
HGNC/MGI/UniProt/NCBI identifiers. Preserve source wording when identity is
ambiguous.

Two different nodes must not share the same displayed text in the same
compartment; `"$SKILL_DIR/scripts/validate_graph.py"` warns when they do,
because the reader cannot tell them apart.

## 7. Relationship extraction and semantics

Every drawn relationship must have its own record and evidence.

Distinguish:

| Relationship | Meaning | Required visual semantics |
|---|---|---|
| Activation | Positive regulation | Directed arrow |
| Inhibition | Negative regulation | T-bar ending at the inhibited target |
| Binding | Physical binding | Undirected connector unless a distinct directed process is evidenced |
| Association | Explicitly reported association | Undirected, labelled connector |
| Phosphorylation | Addition of phosphate | Dashed stroke + `P`; open arrowhead unless a functional effect is evidenced |
| Dephosphorylation | Removal of phosphate | Dashed stroke + `−P`; T-bar when a negative functional effect is evidenced |
| Ubiquitination | Addition of ubiquitin | Dashed stroke + `Ub`; open arrowhead unless a functional effect is evidenced |
| Cleavage | Proteolytic processing | Dashed stroke + process label |
| Degradation | Destruction of an entity | Degradation symbol only when explicitly supported |
| Transcriptional activation/repression | Regulation of gene transcription | Directed positive/negative regulation to the gene/process |
| Catalysis | Enzyme-mediated conversion | Reaction/process representation; not generic gene regulation |
| Recruitment | Recruitment to a site/complex | Directed only when explicitly stated |
| Transport/translocation | Movement between locations | Directed movement with supported origin and destination |
| Secretion/release | Movement out of a cell/compartment | Outward movement |
| Uptake/internalization | Movement into a cell/compartment | Inward movement |
| Dependency | One entity/process is required for another | Label as dependency; do not silently convert to direct activation |

A modification is **always** drawn dashed and never borrows the solid activation
arrow: a negative modification becomes a dashed T-bar, a positive one a dashed
arrowhead (only with `functional_effect_evidence`), anything else a dashed open
arrowhead that claims no regulation. `build_pathway.py` adds an edge-semantics
key listing only the classes actually drawn, so the reader is never left
guessing what a stroke means.

For every relationship, record:
- `interaction_id`;
- `subject_id`;
- `object_id`;
- `relation_type`;
- `directionality`;
- `regulatory_sign`;
- source evidence;
- compartment origin/destination when relevant;
- resolution status.

Rules:
- Activation requires supported direction and positive sign.
- Inhibition requires supported direction and negative sign.
- Modification does not imply functional effect.
- Binding does not imply regulatory sign.
- “Required for”, “associated with”, “correlates with” and “participates in”
  must not be rewritten as direct activation.
- Mark directness only when the source supports it.
- If direction is unclear, mark the relationship unresolved and do not draw it.
- Draw an undirected association only when the source explicitly describes an
  association without direction.
- If direction is known but regulatory sign is not, preserve direction without
  inventing positive/negative regulation.

## 8. Structured graph before drawing

Create a graph JSON using `schemas/graph.schema.json` and the accompanying
validation script.

The graph contains:
- source inventory;
- compartments (optional integer `order` sets the stacking order);
- entities;
- interactions;
- optional `legend` (see §10);
- unresolved items.

Do not draw directly from prose before recording the graph. Validate the graph
before rendering. The graph is the scientific source of truth; SVG is its
visual projection.

## 9. Topology and compartments

Preserve:
- linear sequences;
- branches;
- feedback loops;
- receptor-to-nucleus paths;
- supported transmembrane movements;
- compartment boundaries.

Use only source-supported localization. If localization is unknown, use
`not_specified`; do not place the entity in a biologically meaningful
compartment by guesswork.

`not_specified` is drawn as a **dashed band above the stack**, labelled as not a
cellular position, because a band at the bottom would claim that an unlocalized
upstream ligand sits below the nucleus — the pathway would read backwards.
Declared compartments with no entity are not drawn (the drop list is in the
build report), so the figure has no empty box pretending to hold something.

Do not add edges for visual balance. Do not reverse, merge or omit edges
during layout. Document any intentionally omitted item.

Compartment bands are stacked in the order declared in `compartments` (or by
their integer `order`); the stack is never derived from dictionary order.
Declare them in the physical order you want the reader to see (for example
extracellular → membrane → cytosol → nucleus) and set `order` when the JSON
order does not match.

Feedback edges (target upstream of source) are drawn as arcs over the row that
they must jump, so a loop is visible instead of being folded into one column.

For formal pathway notation, consult SBGN PD, ER or AF as appropriate. Do not
claim SBGN compliance unless the relevant notation rules and validation have
actually been applied.

## 10. SVG construction, encodings and legend

Prefer editable SVG when allowed by the case contract.

- Use unique semantic IDs for entities, interactions, compartments and legends.
- Keep labels as editable text; `build_pathway.py` wraps by measured width and
  never silently truncates (overflow is reported and flagged as `…`), and
  selects a CJK-first font stack for text containing CJK characters (cairo-based
  renderers use only the first available family and would otherwise drop them).
- Write a plain `<svg>` root with a default namespace so editors such as
  Illustrator, Inkscape and browser viewers open the file as SVG.
- Group objects logically.
- Map every SVG entity/edge object to its graph record via `data-entity-id`,
  `data-interaction-id`, `data-source-id`, `data-target-id`.
- Avoid flattening the entire figure into a single bitmap.
- Ensure arrows visibly terminate at their intended targets.
- Use shape and line semantics in addition to colour.
- Inspect the rendered preview for overlap, clipping and missing glyphs.
- **A stroke must not run through an unrelated node.** `build_pathway.py`
  re-routes such an edge through the free gaps between boxes and reports every
  reroute; `validate_svg.py` fails the file if one is still left, because a
  connector that disappears behind a box reads as an edge to that box.
- Edges sharing one target are fanned onto different points of that box edge, so
  an arrowhead and a T-bar do not land on the same pixel.
- Edge labels are placed deterministically: they avoid each other, the node
  boxes and other edges' strokes (same-stroke crossings are allowed; the white
  halo keeps the text legible). Moved and unresolved labels are reported.

### Data encodings and legend

If colour, line width or node size carries a value (expression, significance,
confidence), declare the mapping in the graph and draw a legend:

```json
"legend": {
  "title": "log2FC (this study)",
  "entries": [
    {"fill": "#2c7bb6", "label": "log2FC <= -1"},
    {"fill": "#d7191c", "label": "log2FC >= 1"}
  ]
},
"entities": [
  {"entity_id": "EGFR", "label": "EGFR", "entity_type": "receptor",
   "style": {"fill": "#d7191c", "stroke": "#d7191c"}, "...": "..."}
]
```

`validate_svg.py --graph` then fails when a legend entry is unused or when an
entity colour is missing from the legend, which is the usual cause of a figure
legend that contradicts the picture. Text colour is chosen from the fill
luminance so a dark swatch does not get unreadable dark text.

For source-preserving edits:
1. inspect the original file and inventory IDs/groups;
2. identify only the objects required by the work order;
3. change only those objects and necessary dependent geometry;
4. preserve unrelated IDs and groups;
5. compare before/after object inventories;
6. record added, changed, removed and preserved objects.

Do not promise compatibility with a particular editor unless it has been
tested.

## 11. Validation gates

Run separate validation gates. Passing one does not imply the others passed.

### A. Entity validation
- every displayed entity has a graph record and evidence;
- gene/RNA/protein/complex/cell types are distinguished;
- species, isoform and state are not guessed;
- aliases and identifiers are supported;
- no two nodes in one compartment share the same displayed text.

### B. Relationship validation
- every displayed edge has a graph record and evidence;
- relation type, direction and sign match the source;
- modifications are not automatically interpreted as activation/degradation;
- unresolved relationships are not rendered as asserted edges.

### C. Topology/compartment validation
- SVG topology matches the reviewed graph;
- branches and feedback loops are preserved;
- movement has supported origin and destination;
- compartment stacking matches the declared (physical) order;
- no layout operation changes graph semantics.

### D. Provenance/legend validation
- every visual object maps to a graph record;
- every quantitative encoding maps to supplied data;
- every legend item corresponds to an encoding actually used, and every
  encoding is covered by the legend;
- no unsupported object or value remains.

### E. SVG/render validation
- SVG parses as XML and has a valid viewBox;
- IDs are unique;
- edge endpoints refer to existing graph entities;
- no stroke passes through a third node;
- output opens in the selected renderer;
- actual PNG/PDF exports are generated when required;
- requested pixel size is honoured (`--dpi` is converted explicitly);
- rendered preview is inspected;
- dimensions and resolution meet the case contract.

If a dense figure genuinely admits no clean route, `validate_svg.py
--no-crossing-check` exists, but using it means the exception must be recorded
in `result.json` — not silently skipped.

### F. Print-density check
`build_pathway.py` reports the natural print size and the effective label size
at 180 mm width. A long linear cascade can legitimately exceed a journal column
(below about 5 pt). Treat that as a layout decision to record: split the figure
into panels, shorten edge labels, or state the intended print width. Do not
ship a figure whose printed labels are unreadable without saying so.

A non-background-pixel check can detect an empty render only. It cannot prove
scientific correctness, arrow direction, topology or editability.

## 12. Rendering and result recording

Read the case contract and export only requested formats/dimensions.

`"$SKILL_DIR/scripts/render_svg.py"` tries real backends in order and reports
which one produced the file:

- PNG: resvg-py → resvg CLI → cairosvg → Inkscape → rsvg-convert → PyMuPDF →
  headless Edge/Chrome;
- PDF: Inkscape → rsvg-convert → headless Edge/Chrome (SVG inlined into a page
  sized to the canvas) → cairosvg → PyMuPDF → svglib+reportlab.

It never claims an export that did not happen, and `--check` reports pixel
size, ink ratio, page count, extracted text characters and embedded fonts so a
missing-glyph PDF is visible instead of assumed. Record the actual renderer,
version and parameters.

Write `/app/output/result.json` according to the actual contract. Record:
- source-to-entity and source-to-edge provenance;
- editable source and actual exports;
- validation outcomes;
- unresolved items and conflicts;
- renderer and parameters;
- modifications for editing tasks.

Use only status values allowed by the case contract. Do not claim that a check
passed unless it was actually run.

## 13. Official execution budget

Follow the challenge runtime budget:

- maximum 64 model requests;
- maximum 900 seconds;
- maximum 16384 tokens per response, including reasoning.

Do not impose a 48-request or 700-second hard stop. Save checkpoints after
input inspection, graph extraction, first editable draft, rendering and final
validation. Reserve time for `result.json` validation and final exports.

If the budget is nearly exhausted, stop non-essential refinement, save the
best truthful partial result and document what remains.

## 14. Failure handling

| Failure | Required action |
|---|---|
| Entity identity ambiguous | Preserve source wording; mark unresolved, drawn with a dashed outline |
| Species/isoform unclear | Do not guess |
| Direction unclear | Do not draw a directional edge |
| Relation type unclear | Do not substitute another type |
| Modification consequence unknown | Show modification only |
| Sources conflict | Record both; do not silently reconcile |
| Graph/source disagree | Correct or remove unsupported element |
| SVG parser fails | Preserve diagnostics; repair and re-parse |
| No renderer available | Report each backend and its failure; retain the SVG; do not claim PNG/PDF |
| Preview clipping/overlap | Correct and render again if budget allows |
| Label overflow | Fix wording or widen the box; the build report lists truncated IDs |
| Legend mismatch | Fix the encoding or the legend; validation fails until they agree |
| Edge would cross a node | The builder re-routes it; if the report still lists it, thin the layout or accept `--no-crossing-check` and record the exception |
| Edge label collides | The builder moves it; `edge_label_collisions_unresolved` lists what could not be placed, so shorten the label |
| Figure too dense for print | Record print density, split panels or state the print width |
| Contract field missing/null | Re-run `contract_result.py check --strict`; fill from evidence |
| Check not run | Mark not run |
| Budget exhausted | Save partial artifacts and report honestly |

## 15. Final checklist

- [ ] Actual inputs and work order read.
- [ ] Actual `output_contract` inspected and preserved.
- [ ] Every displayed entity has evidence.
- [ ] Every displayed edge has evidence.
- [ ] Gene/RNA/protein/complex distinctions preserved.
- [ ] Activation and inhibition distinguished.
- [ ] Modification is not automatically interpreted as regulation.
- [ ] Binding and association are not conflated with activation.
- [ ] Unclear direction is unresolved, not drawn as association.
- [ ] Graph topology matches the reviewed representation.
- [ ] Compartment stacking follows the declared physical order.
- [ ] Every visual object maps to a graph record.
- [ ] Legend matches the encodings actually drawn.
- [ ] Actual exports and previews inspected.
- [ ] Unrun checks are not reported as passed.
- [ ] `result.json` conforms to the case contract (checked, not assumed).
- [ ] Final status reflects actual completion.

## 16. Scope and limitations

This Skill supports evidence-based biological mechanism and pathway figures.
It does not replace expert review, establish causality beyond the supplied
evidence, or certify journal figure-policy or formal SBGN compliance unless
those checks have actually been performed.

Known limits of the bundled generator: it is a general editable schematic, not
an SBGN-ML editor; very dense clusters (three or more nodes sharing a column
with several parallel edges) can still crowd labels, and ports are fanned but
not solved as a full edge-routing problem; membrane-spanning receptors are
represented as ordinary nodes inside their compartment band rather than as a
drawn lipid bilayer. Edge routing avoids the boxes it knows about, but it is a
gap-based orthogonal router, not a general obstacle-avoiding spline solver.
