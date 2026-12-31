-- Test table. Replace <BucketName> (2 places) before running.
CREATE EXTERNAL TABLE IF NOT EXISTS github_tech_watch.metrics_test (
  repo_id      bigint,
  repo_name    string,
  stars        bigint,
  forks        bigint,
  pushed_at    timestamp,
  collected_at timestamp
)
PARTITIONED BY (snapshot_date string)
STORED AS PARQUET
LOCATION 's3://<BucketName>/test/curated/github/'
TBLPROPERTIES (
  'projection.enabled' = 'true',
  'projection.snapshot_date.type' = 'date',
  'projection.snapshot_date.format' = 'yyyy-MM-dd',
  'projection.snapshot_date.range' = '2026-12-01,NOW',
  'projection.snapshot_date.interval' = '1',
  'projection.snapshot_date.interval.unit' = 'DAYS',
  'storage.location.template' = 's3://<BucketName>/test/curated/github/snapshot_date=${snapshot_date}/'
);
