-- Ordinary PostgreSQL tables, indexes and reusable views; full business knowledge.
CREATE TABLE plan(id text PRIMARY KEY, scope text NOT NULL, wo text NOT NULL,
 model text, suffix text, wo_qty numeric, remain_qty numeric, snapshot_result_qty numeric,
 period_qty numeric, source_hash text, locator text);
CREATE TABLE report(id text PRIMARY KEY, scope text NOT NULL, wo text NOT NULL,
 model text, org text, pst text, flag text, quantity numeric, source_hash text, locator text);
CREATE TABLE daily(id text REFERENCES plan, source_cell text, quantity numeric);
CREATE INDEX plan_key_idx ON plan(scope,wo,model,suffix);
CREATE INDEX report_key_idx ON report(scope,wo,model);
CREATE VIEW candidate_pairs AS
 SELECT p.id AS plan_id,r.id AS result_id FROM plan p JOIN report r
 ON p.scope=r.scope AND p.wo=r.wo AND p.model||'.'||p.suffix=r.model
 WHERE p.model<>'' AND p.suffix<>'' AND r.model<>'';
CREATE VIEW all_records AS SELECT id FROM plan UNION ALL SELECT id FROM report;
CREATE VIEW daily_sum AS SELECT id,coalesce(sum(quantity),0) AS amount FROM daily GROUP BY id;
