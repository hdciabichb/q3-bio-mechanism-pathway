# Gain evaluation protocol (no fabricated results)

The official challenge provides three fixed cases and compares a baseline
agent with the Skill-enabled agent. Follow the current challenge instructions
for the actual harness, repetitions and trace handling.

This file is a protocol. The package does not contain a measured comparison,
because the baseline and the official cases are produced by the platform.

## Controlled comparison

For each official case:
- use identical source files and task instructions;
- use the same model, tools, permissions and execution budget where the
  evaluation setup permits;
- run the baseline and Skill conditions according to the official repetition
  requirement;
- preserve native, unmodified execution traces;
- do not substitute the synthetic examples in this package for an official case.

## Suggested outcome measures

| Dimension | Measurement |
|---|---|
| Entity correctness | Correct entity identities / all evaluated entities |
| Relation correctness | Correct relation type, direction and sign / all evaluated edges |
| Evidence traceability | Displayed entities and edges with valid source locators |
| Topology fidelity | Preserved required branches, loops and process order |
| Editability | Independent objects, editable text, successful source reopening |
| Export quality | Required exports open and match specified dimensions |
| Efficiency | Wall time, model requests, manual corrections and rerender count |
| Reliability | Completion and defect rates across actual repetitions |

## Reporting

Report raw per-case and per-run observations, then aggregate using a stated
method. Record missing runs and tool failures; do not discard them silently.
Do not invent a baseline, scores, timing values, quality improvements or
statistical significance.

An ablation study may compare:
- full Skill;
- Skill without entity normalization;
- Skill without relation-semantic checks;
- Skill without graph-to-SVG or legend validation.

Only run and report ablations if the evaluation setup permits them.

## What the package can measure by itself

Deterministic machine checks only: `validate_graph.py`, `validate_svg.py`,
`render_svg.py --check`, `contract_result.py check` and the unit tests. These
show that a figure was produced from an evidence-backed graph, that markers and
legend agree with it, and that exports are real files. They cannot show that
the figure beats a baseline agent on the official cases.
