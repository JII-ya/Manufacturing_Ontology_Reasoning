# Methodology

## Association contract

The unit of observation is a selected workbook row. Plan snapshots and production reports retain separate identities, quantity roles and source locations. Candidate association requires equal collection scope, trimmed work order and model expression. The plan expression combines its model and suffix with a literal dot; the report supplies a combined expression. This is the study's bounded query contract.

A candidate link supports comparison of recorded information. It does not establish physical event identity or production completion. An unmatched record means no counterpart was found within the selected files. [Data fields and binding](../data/README.md) specify the input representation.

## Implementation responsibilities

| Stage | Code | Responsibility |
|---|---|---|
| Source reading | `src/source_reader.py` | Select rows with a nonempty trimmed work order; preserve selected cells, numeric lexicals, dates and locators |
| Preparation | `src/prepare.py` | Apply local bindings and emit JSONL, source-column CSV and RDF inputs |
| Semantic mapping | `src/mapping.py` | Assert role types, scoped keys, source links and separate quantity properties; calculate daily Decimal sums |
| Relational queries | `queries/sql/` | Tables, indexes and common candidate/all-record/daily-sum views; scored SELECTs |
| Ontology queries | `experiments/S1/worker.py` | Apply closure or ablation, then evaluate fixed SPARQL queries |
| Reuse | `experiments/S2/worker.py` | Apply the shared model and first six SQL/SPARQL queries to separately bound files |
| Structural validation | `validation/shapes.ttl` | Check ID/source/locator/role constraints and prohibit plan-organization imputation |
| Independent expectations | `validation/oracle_s1.py`, `oracle_s2.py` | Read workbook cells separately and compare row pairs exhaustively; S1 also checks arithmetic |
| Evaluation | `validation/score.py` | Compare answer sets, duplicates, source provenance and condition dependencies |
| Evidence explanation | `src/reconstruct_witnesses.py` | Connect saved candidates to asserted key facts, source locators and axiom paths |

The oracle reads original workbooks rather than mapped inputs or engine answers. Workers run separately from the evaluator. Shared authorship, the source contract and openpyxl library define the limits of this computational independence.

SHACL runs with `inference='none'` after O1 closure and checks the specified structural constraints. Source-and-axiom witnesses are reconstructed by postprocessing; they are not reasoner-issued proof certificates.

## Competency questions

| CQ | Query file stem | Answer unit | Interpretation |
|---|---|---|---|
| CQ1 | `all_records` | Record ID | Selected records under the common record type |
| CQ2 | `plan_records` | Plan ID | Plan snapshot records |
| CQ3 | `result_records` | Report ID | Production report records |
| CQ4 | `candidate_pairs` | Plan/report ID pair | Scoped candidate associations |
| CQ5 | `unmatched_plan` | Plan ID | Plans without a matching report in the input scope |
| CQ6 | `unmatched_result` | Report ID | Reports without a matching plan in the input scope |
| CQ7 | `wo_arithmetic_difference` | Plan ID | Work-order quantity differs from remaining plus snapshot-result quantity |
| CQ8 | `period_arithmetic_difference` | Plan ID | Period quantity differs from the sum of displayed numeric daily cells |

S1 evaluates CQ1–CQ8; S2 evaluates CQ1–CQ6. CQ7–CQ8 are descriptive arithmetic checks. Blank daily cells contribute no term to the sum; they are not observed zeros. The S1 oracle stops if a required numeric value is unresolved, including an unevaluated formula.

## Entailment and ablations

The TBox contains five classes, five object properties and twenty-one datatype properties. Plan and report records are disjoint subclasses of `ManufacturingRecord`. The `source` property's domain supplies another route to that common type.

Mapping explicitly asserts `planKey` and `resultKey`. OWL RL uses `resultKey owl:inverseOf keyResult`, followed by the chain `(planKey keyResult)`, to entail `candidateResult`. Initial mapping does not assert the inverse relation, candidate relation or common record type.

B1 retains the asserted graph and TBox while omitting closure. Inverse ablation removes the inverse-property triple; chain ablation removes the property-chain axiom triple; subclass ablation removes the two subclass triples while retaining domain/range declarations. The separate `planKey/^resultKey` SPARQL control follows explicit key facts without closure and is outside the main CQ denominator.

Domain/range typing is shared by RDFS and OWL. Inverse and property-chain axioms provide the OWL relationship mechanisms. Python arithmetic, key construction and source tracing have separate implementation roles.

## Metrics

For expected ID set E and returned ID set A:

- TP = |A ∩ E|; FP = |A − E|; FN = |E − A|.
- Precision = TP/(TP+FP); recall = TP/(TP+FN).
- F1 = 2TP/(2TP+FP+FN).
- Exact CQ match requires A = E and no duplicate output rows.

S1 records an undefined ratio as null when its denominator is zero; empty/empty can still be an exact match. S2 uses precision 1 for empty/empty, 0 for empty/nonempty, and recall 1 for an empty expected set. All evaluated S2 expected sets were nonempty. The scorer retains each study's convention.

Micro totals count query-tagged answer occurrences: a record may contribute to multiple queries. Exact CQ matches, answer-set metrics, distinct inferred facts and provenance equality are reported separately. S1, S2 and the path controls retain separate denominators.

## Interpretation

S2 assesses reuse on the same source templates. Source binding, loading, validation, provenance and execution work accompany the shared definitions and queries. The previously exposed datasets support a source-grounded implementation study rather than blind field validation. Results address recorded relationships and query behavior; single-run timing observations do not establish execution-speed advantages.
