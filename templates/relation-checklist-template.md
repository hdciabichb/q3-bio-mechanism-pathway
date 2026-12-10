# Entity and interaction evidence checklist

Complete this worksheet before drawing. Unresolved relationships must not be
converted into visually asserted edges.

## Source inventory

| Source ID | Filename | Source type | Page/section/figure/table locator | Readable? | Conflicts/limitations |
|---|---|---|---|---|---|
| SRC-001 | | | | | |

## Entity inventory

| Entity ID | Source label | Display label | Type | Species | Isoform/state | Compartment | Source locator | Evidence excerpt | Resolution |
|---|---|---|---|---|---|---|---|---|---|
| ENT-001 | | | | | | | | | resolved / ambiguous / unresolved |

- [ ] Gene, RNA, protein and complex are distinguished.
- [ ] Species and isoform are supported.
- [ ] Aliases are source-supported.
- [ ] Compartment localization is supported or marked not specified.

## Interaction inventory

| Interaction ID | Subject | Object | Relation type | Directionality | Regulatory sign | Source locator | Evidence excerpt | Resolution |
|---|---|---|---|---|---|---|---|---|
| INT-001 | | | | directed / undirected / unresolved | positive / negative / neutral / N/A | | | |

- [ ] Activation is explicitly supported.
- [ ] Inhibition is explicitly supported.
- [ ] Phosphorylation is not automatically interpreted as activation.
- [ ] Ubiquitination is not automatically interpreted as degradation.
- [ ] Binding is not automatically interpreted as regulation.
- [ ] Transport has supported origin and destination.
- [ ] Directness is not inferred from pathway-level language.
- [ ] Unclear direction is left unresolved and omitted from asserted edges.

## Source-to-figure mapping

| SVG object ID | Object type | Entity/interaction ID | Evidence locator | Visual semantics | Verified |
|---|---|---|---|---|---|
| | node / edge / compartment / legend | | | | yes / no / not run |

## Validation record

| Gate | Check | Result | Evidence/log | Remaining issue |
|---|---|---|---|---|
| A | Entity identity and evidence | passed / failed / not_run | | |
| B | Relation type, direction and sign | passed / failed / not_run | | |
| C | Topology and compartments | passed / failed / not_run | | |
| D | Provenance and legend mapping | passed / failed / not_run | | |
| E | SVG parse, rendering and preview | passed / failed / not_run | | |

A non-empty PNG check is only a render-integrity check. It does not prove
scientific correctness, relationship direction or editability.

## Unresolved items

| Item | Unknown/conflicting information | Source locator | Why not drawn/resolved | Next action |
|---|---|---|---|---|
| | | | | |
