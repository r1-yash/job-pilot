# job-pilot MCP server

The Python MCP server behind the job-pilot plugin. See the repository README for setup and usage.

It provides 18 tools: `doctor`, `init_workspace`, `extract_resume_text`, `build_resume`, `fetch_jobs`, `add_job`, `tracker_list`, `tracker_set`, `tracker_summary`, `outcomes_summary`, `stage_upload`, `submit_check`, `submit_next`, `submit_log`, `open_dashboard`, `queue_next`, `queue_update` and `benchmark_report`.

Run the tests with `uv run pytest`.
