-- Star ranking on one day (change the date).
SELECT RANK() OVER (ORDER BY stars DESC) AS star_rank, repo_name, stars, forks
FROM github_tech_watch.metrics
WHERE snapshot_date = '2026-12-30'
ORDER BY star_rank;
