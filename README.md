## Data Lake Design

### Architecture

```mermaid
flowchart LR
    API[GitHub REST API] -->|Collect only if today's Raw is missing| RAW[(S3 raw<br>snapshot.json)]
    RAW -->|Transform| CUR[(S3 curated<br>metrics.parquet)]
    CUR --> ATHENA[Athena] --> REPORT[Weekly report]
```

| Layer | Location | Purpose | Overwritable |
| --- | --- | --- | --- |
| Raw | `raw/github/snapshot_date=YYYY-MM-DD/snapshot.json` | Original API responses; input for reprocessing | No |
| Curated | `curated/github/snapshot_date=YYYY-MM-DD/metrics.parquet` | Analytics; can be rebuilt from Raw | Yes |

Each day is stored in its own partition, preserving history.

### Schema (Curated)

| Column | Type | Nullable | Description |
| --- | --- | --- | --- |
| `repo_id` | int64 | No | GitHub repository ID (`id`) |
| `repo_name` | string | No | `owner/repo` (`full_name`) |
| `stars` | int64 | No | `stargazers_count` |
| `forks` | int64 | No | `forks_count` |
| `pushed_at` | string | Yes | Last push time (UTC, ISO 8601) |
| `collected_at` | string | No | Collection time (UTC, ISO 8601) |

- `snapshot_date` (string, YYYY-MM-DD) is the partition key and is not stored inside the Parquet file.
- The unique key is `snapshot_date + repo_id`. A renamed repository is identified by its `repo_id`. The transform fails on duplicates.

### Timestamp Semantics

- `snapshot_date`: UTC date fixed once at the start of a run. It does not change even if collection crosses midnight.
- `collected_at`: Time the values were fetched from the API. Re-running the transform keeps the value recorded in Raw.
- `pushed_at`: Time of the last push on GitHub, not the collection time.
- `stars` / `forks`: Values as of `collected_at`.

### Runs and Reruns

| Situation | Behavior |
| --- | --- |
| Normal run for today, no Raw | Collect, save Raw, then transform |
| Normal run for today, Raw exists | Skip the API and transform from Raw |
| Transform only (date specified) | Read Raw and transform; fail if Raw is missing |
| Raw missing for a past date | Leave the gap; never backfill with current API values |

- Raw is saved only when all repositories are fetched successfully.
- The Raw existence check treats "not found" differently from permission or network errors; the latter fail the run.
- Raw is written with an S3 conditional write (`IfNoneMatch="*"`), so concurrent runs cannot overwrite it.