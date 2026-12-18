# Reproducibility

## Environment and execution status

Historical execution used Python 3.12.3, PostgreSQL 18.7, RDFLib 7.1.4, OWL-RL 7.1.3, pySHACL 0.30.1, openpyxl 3.1.5 and et-xmlfile 2.0.0. See [recorded environment](../experiments/recorded_environment.json) and [requirements](../requirements.txt).

The execution wrappers externalize workbook bindings, working directories and PostgreSQL settings; the S2 launcher connects the retained reader, workers and evaluator. **These distribution wrappers have not been validated end to end.** The commands below describe their intended local use with authorized data.

The isolated launcher requires Linux x86-64, Landlock ABI 6 or later, seccomp and permitted host system calls. SQL uses loopback TCP; the isolation policy limits the TCP port rather than the destination IP. PostgreSQL must be supplied locally with a restricted reader role. Direct dependency pins are provided; a full environment image is not included.

## 1. Install dependencies

From the repository root:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B validation/static_check.py
```

The checker parses code, configuration, Turtle and SPARQL and checks relative links. It requires no enterprise data and does not execute the research pipeline.

## 2. Configure and prepare inputs

Create a private area outside the repository. Replace the example path below with your local location:

```bash
export MFG_PRIVATE="/absolute/local/private-study"
mkdir -p "$MFG_PRIVATE/config"
cp data/source_binding.template.json "$MFG_PRIVATE/config/S1.json"
cp data/source_binding.template.json "$MFG_PRIVATE/config/S2.json"
```

Complete both files according to the [binding contract](../data/README.md), using authorized originals and verified hashes. Then prepare fresh work directories:

```bash
.venv/bin/python -B src/prepare.py --binding "$MFG_PRIVATE/config/S1.json" --work "$MFG_PRIVATE/S1"
.venv/bin/python -B src/prepare.py --binding "$MFG_PRIVATE/config/S2.json" --work "$MFG_PRIVATE/S2"
```

The S1/S2 work directories must not already exist. Outputs include `inputs/plan_records.jsonl`, `result_records.jsonl`, source-column CSVs, `asserted.ttl` and `evidence/mapping_trace.json`. Both studies share the reader and mapping.

## 3. Generate independent expected IDs

```bash
.venv/bin/python -B experiments/run.py oracle --study S1 --work "$MFG_PRIVATE/S1" --binding "$MFG_PRIVATE/config/S1.json"
.venv/bin/python -B experiments/run.py oracle --study S2 --work "$MFG_PRIVATE/S2" --binding "$MFG_PRIVATE/config/S2.json"
```

Each oracle reads its bound original workbooks separately from mapped inputs and writes `<work>/evaluator/answers/expected.json`. Generate these files before method execution.

## 4. Load PostgreSQL

Use an existing local database, an authorized loading role and a pre-existing SELECT-only reader without superuser, database-creation or role-creation privileges. Configure local authentication; an explicit private `PGPASSFILE` can be supplied when needed. The port must be between 1024 and 65535.

Replace the database and role examples with local settings:

```bash
export PGHOST=127.0.0.1
export PGPORT=5432
export PGDATABASE=LOCAL_RESEARCH_DATABASE
export PGUSER=LOCAL_LOADER_ROLE
.venv/bin/python -B src/load_postgres.py --work "$MFG_PRIVATE/S1" --schema s1_eval --reader local_research_reader
.venv/bin/python -B src/load_postgres.py --work "$MFG_PRIVATE/S2" --schema s2_eval --reader local_research_reader
```

The loader creates fresh schemas, applies the common SQL definitions, copies prepared CSVs and grants SELECT to the named reader. Server installation and startup are managed separately.

## 5. Run the comparison conditions

```bash
export PGUSER=local_research_reader
export MFG_PGSCHEMA=s1_eval
.venv/bin/python -B experiments/run.py methods --study S1 --work "$MFG_PRIVATE/S1" --run-name run_001
export MFG_PGSCHEMA=s2_eval
.venv/bin/python -B experiments/run.py methods --study S2 --work "$MFG_PRIVATE/S2" --run-name run_001
```

S1 runs B0, B1, O1, three axiom ablations and a separate path control. S2 runs SQL, O1 and PATH. The launcher freezes code/input/expected-file hashes and separates workers from the evaluator. Preserve assertions by running without Python `-O`. Isolation failure stops execution.

Use new run names for further executions and retain failed-run logs in the private work area.

## 6. Score and inspect evidence

```bash
.venv/bin/python -B validation/score.py --study S1 --work "$MFG_PRIVATE/S1" --run-name run_001
.venv/bin/python -B validation/score.py --study S2 --work "$MFG_PRIVATE/S2" --run-name run_001
.venv/bin/python -B src/reconstruct_witnesses.py --study S1 --work "$MFG_PRIVATE/S1" --run-name run_001
.venv/bin/python -B src/reconstruct_witnesses.py --study S2 --work "$MFG_PRIVATE/S2" --run-name run_001
```

Inspect `runs/run_001/evaluation/summary.json`, `query_metrics.csv`, `answer_id_audit.json` and `runs/run_001/source_witnesses.json`. These provide CQ metrics, condition comparisons, source-provenance checks and reconstructed paths. [Methodology](METHODOLOGY.md) defines their interpretation.

## Recalculation and historical comparison

| Task | Required materials |
|---|---|
| Recalculate answers and metrics | Authorized original workbooks, exact source bindings and collection scopes, this code and the execution environment above. The independent readers generate expected IDs from the workbooks. |
| Compare with historical results | The recalculated outputs plus restricted saved answer IDs, CQ metrics, provenance records and the original input/configuration/version records. Original file IDs and scopes are required for ID-level comparison. |

Historical result tables are comparison evidence, not inputs to the independent readers or evaluated methods. Without private inputs, the repository supports method inspection and static checks. Access conditions are described in [Data availability](../README.md#data-availability-and-rights).
