-- Star change since the previous recorded day (gaps are allowed).
WITH history AS (
  SELECT snapshot_date, repo_name, stars,
         LAG(snapshot_date) OVER (PARTITION BY repo_id ORDER BY snapshot_date) AS prev_date,
         LAG(stars) OVER (PARTITION BY repo_id ORDER BY snapshot_date) AS prev_stars
  FROM github_tech_watch.metrics
)
SELECT snapshot_date, prev_date, repo_name, stars,
       stars - prev_stars AS star_diff,
       ROUND(100.0 * (stars - prev_stars) / NULLIF(prev_stars, 0), 3) AS growth_pct
FROM history
WHERE prev_date IS NOT NULL
ORDER BY snapshot_date DESC, star_diff DESC;
