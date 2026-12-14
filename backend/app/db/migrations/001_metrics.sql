\set ON_ERROR_STOP on
BEGIN;
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE TABLE IF NOT EXISTS metrics (
    time timestamptz NOT NULL,
    service text NOT NULL,
    instance_id text NOT NULL,
    metric_name text NOT NULL,
    value double precision NOT NULL,
    tags jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (service, instance_id, metric_name, time)
);
SELECT create_hypertable('metrics', 'time', if_not_exists => true);
CREATE INDEX IF NOT EXISTS metrics_service_time ON metrics (service, time DESC);

-- Generate the three identical rollup definitions with psql. Keep the current
-- bucket visible while its background refresh is still pending.
SELECT format(
    'CREATE MATERIALIZED VIEW IF NOT EXISTS %I
     WITH (timescaledb.continuous, timescaledb.materialized_only=false) AS
     SELECT time_bucket(%L::interval, time) AS bucket, service, metric_name,
            avg(value) AS avg_value, min(value) AS min_value, max(value) AS max_value,
            count(*) AS sample_count
     FROM metrics GROUP BY 1, 2, 3 WITH NO DATA',
    'metrics_' || suffix, width
)
FROM (VALUES ('1m', '1 minute'), ('5m', '5 minutes'), ('1h', '1 hour')) AS widths(suffix, width)
\gexec
SELECT add_continuous_aggregate_policy(view_name::regclass,
    start_offset => NULL::interval, end_offset => width,
    schedule_interval => width, if_not_exists => true)
FROM (VALUES ('metrics_1m', interval '1 minute'), ('metrics_5m', interval '5 minutes'),
             ('metrics_1h', interval '1 hour')) AS policies(view_name, width);
COMMIT;
