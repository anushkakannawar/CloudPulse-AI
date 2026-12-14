CREATE TABLE billing_hours (
    hour timestamptz NOT NULL, service text NOT NULL, resource text NOT NULL,
    sku text NOT NULL, quantity double precision NOT NULL, cpu_peak double precision,
    io_ops bigint, cost numeric(14,6) NOT NULL,
    PRIMARY KEY (service,resource,hour)
);
CREATE INDEX billing_by_hour ON billing_hours(hour);
CREATE TABLE cost_reviews (id text PRIMARY KEY, requested_at timestamptz NOT NULL DEFAULT now());
