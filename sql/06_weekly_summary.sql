-- First vs last recorded value per repository. NULL diff if only one day.
-- {table}, {start}, {end} are filled in by src/report.py.
WITH ranked AS (
  SELECT repo_id, repo_name, stars, forks, pushed_at, snapshot_date,
         ROW_NUMBER() OVER (PARTITION BY repo_id ORDER BY snapshot_date) AS first_rank,
         ROW_NUMBER() OVER (PARTITION BY repo_id ORDER BY snapshot_date DESC) AS last_rank
  FROM {table}
  WHERE snapshot_date BETWEEN '{start}' AND '{end}'
),
summary AS (
  SELECT repo_id,
         COUNT(*) AS days,
         MIN(snapshot_date) AS first_date,
         MAX(snapshot_date) AS last_date,
         MAX(CASE WHEN first_rank = 1 THEN stars END) AS first_stars,
         MAX(CASE WHEN last_rank = 1 THEN stars END) AS last_stars,
         MAX(CASE WHEN first_rank = 1 THEN forks END) AS first_forks,
         MAX(CASE WHEN last_rank = 1 THEN forks END) AS last_forks,
         MAX(CASE WHEN last_rank = 1 THEN repo_name END) AS repo_name,
         MAX(CASE WHEN last_rank = 1 THEN pushed_at END) AS pushed_at
  FROM ranked
  GROUP BY repo_id
)
SELECT repo_name, days, first_date, last_date,
       last_stars AS stars,
       CASE WHEN days > 1 THEN last_stars - first_stars END AS star_diff,
       last_forks AS forks,
       CASE WHEN days > 1 THEN last_forks - first_forks END AS fork_diff,
       pushed_at
FROM summary
ORDER BY repo_name
