CREATE TABLE alerts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), service text NOT NULL, instance_id text NOT NULL,
 metric text NOT NULL, severity text NOT NULL, status text NOT NULL DEFAULT 'ACTIVE',
 observed_at timestamptz NOT NULL, last_seen timestamptz NOT NULL,
 snapshot jsonb NOT NULL, history jsonb NOT NULL, explanation jsonb,
 resolved_at timestamptz
);
CREATE UNIQUE INDEX alert_open ON alerts(service,instance_id,metric) WHERE status IN ('ACTIVE','ACKNOWLEDGED');
CREATE TABLE analysis_cursors(service text, instance_id text, observed_at timestamptz NOT NULL, PRIMARY KEY(service,instance_id));
