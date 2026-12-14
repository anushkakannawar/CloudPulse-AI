CREATE TABLE agent_runs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), alert_id uuid NOT NULL REFERENCES alerts(id),
 target text NOT NULL, status text NOT NULL, proposal jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), deployed_at timestamptz,
 pr_url text, pr_number integer, verification jsonb, UNIQUE(alert_id,target)
);
