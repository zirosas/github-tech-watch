# GitHub Tech Watch

A daily snapshot pipeline for GitHub repository metrics:
GitHub REST API → Lambda → S3 (raw JSON / Parquet) → Athena → Markdown weekly report.

## Testing

```bash
uv sync
uv run pytest
```

Tests run offline with mocks and local fixtures. They need no GitHub token or
AWS account, and network connections are blocked. GitHub Actions runs them on
every push and pull request.

| Area | Covered |
|---|---|
| API client | timeouts, retries, HTTP errors, rate limits, no partial snapshot |
| Data quality | missing fields, duplicate IDs, negative and non-integer counts |
| Lambda handler | same-day rerun reuses raw data, past dates are not collected |
| Report | missing days, single-day data, pagination, query failure and timeout |

Not covered: real AWS resources, IAM permissions, Athena SQL dialect
differences (the weekly SQL is tested with DuckDB).
