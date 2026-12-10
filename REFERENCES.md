# Public references consulted

This package is an independent implementation. The resources below informed
general design principles or supplied the pathway relations used in the local
acceptance fixtures; no source code was copied into the scripts.

1. Systems Biology Graphical Notation (SBGN), specifications:
   https://sbgn.github.io/specifications
   Process Description (PD), Entity Relationship (ER) and Activity Flow (AF)
   as three complementary projections of the same biology.

2. SBGN Process Description Level 1 Version 2.1:
   https://pubmed.ncbi.nlm.nih.gov/41569652/
   Reference for distinguishing entity pools, processes and arcs; this package
   does not claim SBGN-ML compliance.

3. W3C Scalable Vector Graphics (SVG) 1.1 / SVG 2:
   https://www.w3.org/TR/SVG11/ , https://www.w3.org/TR/SVG2/
   Basis for the editable handoff: default namespace, `viewBox`, text as text,
   marker semantics.

4. KEGG pathway maps (used only for local acceptance fixtures, outside the
   submission package):
   - hsa04010 MAPK signaling pathway: https://www.genome.jp/pathway/hsa04010
   - hsa04115 p53 signaling pathway: https://www.genome.jp/pathway/hsa04115

5. Official challenge guide for this task:
   https://play.bohrium.com/challenge/challenge-83d4f050/guide
   The actual case inputs and `output_contract` remain authoritative.

6. JSON Schema 2020-12: https://json-schema.org/draft/2020-12/
   Shape of `schemas/graph.schema.json`.
