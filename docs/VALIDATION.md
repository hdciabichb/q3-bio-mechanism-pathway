# Validation model and limits

## Graph validation

`validate_graph.py` performs deterministic structural checks:

- required top-level fields and identifiers;
- unique IDs;
- source evidence references (source id, locator, excerpt);
- entity and compartment references;
- entity types, relation types, directionality and regulatory-sign constraints;
- transport origin/destination;
- modification relations that claim a regulatory sign without
  `functional_effect_evidence`;
- duplicate display labels inside one compartment (warning);
- legend shape (entries are objects with a label and a hex fill);
- unresolved-direction warnings.

It does not parse the cited paper or determine whether an excerpt logically
supports the assigned relation. That remains an evidence-review task.

## SVG validation

`validate_svg.py` checks:

- XML parseability, root `<svg>`, positive `viewBox`, width/height consistency;
- duplicate IDs, `script`/`foreignObject`, external or embedded raster images;
- graph-to-SVG entity and interaction coverage (both directions);
- source/target consistency for each interaction;
- graph-to-SVG geometry: no stroke may run through a third node
  (`--no-crossing-check` skips this, and the report records that it was skipped);
- marker semantics: inhibition ends in a T-bar, activation in a solid arrowhead,
  a modification is always dashed and uses the open arrowhead unless
  `functional_effect_evidence` upgrades it to a solid arrow (positive) or a
  T-bar (negative), undirected relations must have no arrow marker;
- every entity group carries non-empty text;
- legend consistency: no unused legend entry, no entity colour outside the
  legend, warning when colours are encoded without any legend.

`build_pathway.py` reports the layout decisions that validation cannot undo:

- `rerouted_to_avoid_nodes` / `still_crossing_nodes`;
- `edge_labels_moved` / `edge_label_collisions_unresolved`;
- `edge_classes` + `edge_key_drawn` (the key lists only the classes drawn);
- `lane_order`, `omitted_empty_compartments`, `unlocalized_entities`.

It does not measure text bounding boxes against real glyph metrics, arrow-tip
geometry, or journal-specific visual quality.

## Print density

`build_pathway.py` reports `print_density` in its JSON report:

- `natural_size_inch`: canvas size at 96 dpi;
- `font_pt_at_180mm`: what the label size becomes at a 180 mm print width;
- `below_threshold`: true when that is under 5 pt.

A long linear cascade genuinely cannot hold readable labels in one journal
column. The report makes that a recorded decision (split panels, shorten
labels, or state the print width) instead of an invisible defect.

## Rendering

`render_svg.py` tries real backends in order and prints which one wrote the
file plus the failures of the others. `--check` reports pixel size, ink ratio,
PDF page count, extracted text characters and embedded fonts. None of these
prove scientific correctness; they only show that a real file was produced and
that text did not silently disappear.

## Formal pathway notation

SBGN offers Process Description (PD), Entity Relationship (ER) and Activity
Flow (AF) languages. They are complementary projections and are not
interchangeable. This package's generated SVG is a general editable pathway
schematic, not an SBGN-ML implementation. Do not claim SBGN compliance without
using the applicable specification and validator.
