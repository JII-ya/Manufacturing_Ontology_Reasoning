# manufacturing-ontology-reasoning

Research code for **Representing and Inferring Relationships in Manufacturing Plan–Report Data: An Empirical Comparison of Ontology Reasoning and Relational Queries**.

국문 제목: 제조 생산계획–실적의 관계 표현과 추론: 온톨로지와 관계형 방식의 실증 비교

## Research problem

Reviewing a production plan alongside its reports requires bringing together records with different roles and representations. A plan stores model and suffix separately, while a report uses a combined expression; one plan row may correspond to several report rows. Each record also carries its own quantity context and source location.

This study links these records within a defined source collection and makes each candidate connection traceable to source cells and relationship definitions. It asks: **What functions does an ontology provide for representing and using plan–report relationships, and how do these differ from relational queries?** SQL implements the same association contract. Candidate links support review of recorded information; physical production completion requires separate evidence.

## Research pipeline

```mermaid
flowchart TD
    A[Authorized private workbooks] --> B[Read cells; retain numeric lexicals and source roles]
    B --> C[Trim identifiers; compose model expression; retain file-row identity]
    C --> D[RDF mapping: role types, scoped keys, source links and numeric projections]
    T[TBox: inverse and property-chain axioms] --> D
    D --> E[OWL RL closure or controlled ablation]
    E --> F[Fixed SPARQL CQs and separate provenance query]
    E --> H[Scoped SHACL checks]
    C --> J[Source-column CSVs]
    J --> K[PostgreSQL tables, indexes and shared views]
    K --> L[SQL CQs and provenance query]
    A --> O[Separate workbook reader: exhaustive pair comparison and Decimal checks]
    O --> P[Expected answer IDs; evaluator-only]
    F --> Q[Set comparison: TP / FP / FN and exact CQ match]
    L --> Q
    P --> Q
    D --> W[Postprocessed source-and-axiom witnesses]
    F --> W
    D --> X[Explicit SPARQL path without closure]
    X --> Q
```

Python reads and normalizes selected cells, constructs scoped keys and preserves source locators. OWL RL derives relationships; SPARQL retrieves answers; SHACL checks record structure and roles. SQL operates on the same source-column projections. A separate workbook reader calculates expected IDs for evaluation.

## Ontology model

![Application ontology](figures/ontology_model.svg)

Dashed teal arrows mark `keyResult` and `candidateResult`, whose record-level links follow from inverse and chain axioms. Solid arrows show the remaining declared class and property structure.

The [TBox](ontology/schema.ttl) defines `ManufacturingRecord`, `PlanSnapshotRecord`, `ProductionReportRecord`, `CollectionScopedAssociationKey` and `SourceFile`. Plan and report classes are disjoint, and their quantities retain separate properties.

Mapping asserts `planKey(plan, key)` and `resultKey(report, key)`. The inverse axiom supplies `keyResult(key, report)`; the chain `planKey ∘ keyResult` entails `candidateResult(plan, report)`. The shared key encodes collection scope, trimmed work order and normalized model expression. Source links connect each record to its workbook evidence.

## Experimental design

S1 evaluates eight competency questions (CQs): all records, plans, reports, candidate pairs, unmatched plans, unmatched reports and two arithmetic diagnostics. Conditions comprise SQL (B0), fixed RDF queries without closure (B1), OWL RL (O1), and inverse, chain and subclass ablations. B1 isolates the reasoning component under fixed queries.

S2 applies the first six CQs to separate files using the same templates and shared definitions. Explicit SPARQL paths provide an additional control outside the CQ denominator. Evaluation uses answer-ID precision, recall, F1, duplicate-aware exact matches and provenance checks. [Methodology](docs/METHODOLOGY.md) defines the contracts and denominators.

## Main results

| Evaluation | Finding |
|---|---|
| SQL and O1 | Equal answer sets and candidate-source provenance |
| B1: closure omitted | Common-type and relationship-dependent answers change |
| Inverse or chain removal | Candidate and unmatched answers change; unrelated answers remain equal |
| Subclass removal | Answers remain equal through the alternative `source` domain typing path |
| Explicit SPARQL path | The same candidate relationships are retrieved without closure |
| S2 reuse | Both SQL and O1 reuse core rules and queries with new source bindings, loading and validation |

The results connect source records to named relationships and reusable queries. Axiom removal identifies the reasoning steps that contribute to the answers, while SQL and explicit paths demonstrate equivalent retrieval of the candidate links.

## Repository structure

| Directory | Contents |
|---|---|
| `ontology/`, `figures/` | TBox and model diagram |
| `src/` | Reading, mapping, preparation, database loading and witnesses |
| `queries/` | SQL schema/views/SELECTs and SPARQL CQs/path control |
| `validation/` | SHACL, independent oracles, scoring and static checker |
| `experiments/S1/`, `experiments/S2/` | Study configurations and workers |
| `data/`, `docs/` | Binding contract, methodology and reproduction instructions |

## Installation and execution

Use Python 3.12 and the pinned dependencies:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B validation/static_check.py
```

Full execution requires authorized workbooks and bindings, local PostgreSQL, and Linux x86-64 with Landlock ABI 6 or later. Follow [Reproducibility](docs/REPRODUCIBILITY.md) to prepare inputs, calculate expected IDs, load SQL tables, run conditions and score outputs. Historical versions are recorded in `experiments/recorded_environment.json`.

## Data availability and rights

Enterprise workbooks, original column mappings, answer IDs and quantitative result tables are restricted. Recalculation requires authorized workbooks and bindings; comparison with historical results additionally requires the saved outputs. This repository provides code, models and qualitative findings. See the [data contract](data/README.md).

No repository license has been assigned. Code, model and figure distribution remains subject to rights-holder approval; dependencies retain their own licenses.

## Citation

Cite the manuscript by **전혜지** using the title above and [CITATION.cff](CITATION.cff). Its current status is an unpublished manuscript.
