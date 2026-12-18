# Data and local bindings

The reader accepts two workbook roles, `PLAN` and `REPORT`, for each study. Original workbooks and column mappings require authorized access; see [Data availability](../README.md#data-availability-and-rights). `source_binding.template.json` provides the configuration structure without source values.

## Record fields

These are research record fields; worksheet column positions are supplied locally.

| Fields | Type | Meaning |
|---|---|---|
| `record_id` | string | Source-file ID plus physical row number |
| `collection_scope` | string | Explicit source-collection boundary |
| `work_order` | string | Identifier with leading/trailing whitespace removed |
| `model`, `suffix` | string, plan | Separate components of the plan model expression |
| `model_suffix` | string or null | Composed plan expression or trimmed report expression |
| `org` | string or null | Report context; plan organization remains unresolved |
| `pst` | ISO date string or null | Calendar date (`YYYY-MM-DD`) from a date/datetime cell or a valid `YYYY.MM.DD` string; null for unsupported, invalid or empty values |
| `pst_datetime` | ISO datetime string or null | Full `isoformat()` value only when openpyxl returns a `datetime.datetime`; otherwise null, even when `pst` is populated |
| `wo_status`, `plan_result` | string | Recorded source labels |
| `wo_qty`, `remain_qty`, `snapshot_result_qty`, `period_qty` | decimal lexical string or null | Distinct plan quantity roles |
| `result_quantity` | decimal lexical string or null | Individual report quantity |
| `daily_quantities` | list, plan | Selected daily cells, date, numeric lexical, quantity and status |
| `source` | object | File ID/hash, sheet, row, locator and local path |
| `raw_fields` | object | Selected raw values and normalization evidence |

The reader retains date-cell values, formats and available numeric lexicals in `raw_fields`. A midnight value in `pst_datetime` can reflect Excel date formatting rather than observed time precision. The business meaning of the `PST` label and its timezone remain unresolved; the reader assigns neither. See `date_info()` in [source_reader.py](../src/source_reader.py).

The header occupies row 1; records start at row 2. Rows with an empty trimmed work order are excluded. Other missing values remain in the selected records. Identifier case and internal characters are preserved. Plan `model_suffix` joins model and suffix with a literal dot only when both are nonempty; otherwise it is null.

## Binding configuration

Copy [source_binding.template.json](source_binding.template.json) to a private location outside the repository and complete:

| Setting | Required content |
|---|---|
| `study` | `S1` or `S2` |
| `scope` | Collection token using letters, digits, underscore, dot, colon or hyphen |
| `sources.PLAN`, `sources.REPORT` | Absolute local `source_path`, `sheet`, distinct `file_id` and verified lowercase `sha256` |
| `columns.<role>.work_order`, `.date` | Approved Excel column letters |
| `code_fields` | Column-to-field map: plan `model`, `suffix`, `wo_status`; report `org`, `model_suffix`, `plan_result` |
| `quantities` | Column-to-field map: plan `wo_qty`, `remain_qty`, `period_qty`, `snapshot_result_qty`; report `result_quantity` |
| `PLAN.daily` | Original ordered list of displayed daily columns |
| `selected_columns` | Original locator order, containing exactly the selected fields without duplicates |

S1 and S2 use the same source templates. Historical ID-level comparison requires the original file IDs, scopes and bindings. Obtain these from the authorized source inventory and data dictionary.

## Generated files

Preparation produces JSONL, CSV, RDF and mapping traces in the chosen work directory. Evaluation adds expected IDs, results and source witnesses. Keep this work directory and populated bindings outside the repository because they contain source-derived information. [Reproducibility](../docs/REPRODUCIBILITY.md) gives the command sequence.
