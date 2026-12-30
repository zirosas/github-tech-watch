-- Last push per repository on one day (change the date). Times are UTC.
SELECT repo_name, pushed_at,
       date_diff('day', pushed_at, collected_at) AS days_since_push
FROM github_tech_watch.metrics
WHERE snapshot_date = '2026-12-30'
ORDER BY pushed_at DESC;
