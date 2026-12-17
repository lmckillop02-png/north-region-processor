NORTH REGION REPORT PROCESSOR — PRIVATE CONTAINER DRAFT

Purpose
- Provides a private HTTP endpoint for the existing Python extraction and review-dataset builder.
- Intended to be called by a future Cloudflare Worker integration using a server-side Bearer token.
- Does NOT connect to R2, publish dashboard data, or change the live dashboard.

Build
  docker build -f Dockerfile.processor -t north-region-processor .

Run locally
  docker run --rm -p 8080:8080 -e PROCESSOR_TOKEN='use-a-long-random-secret' north-region-processor

Health
  GET /health

Process
  POST /process-week (multipart form)
  Fields: week=2026-W50; files=<all original report files>
  Header: Authorization: Bearer <PROCESSOR_TOKEN>

The endpoint returns REVIEW_ONLY_NOT_PUBLISHED JSON. It enforces authentication, week format, file extension, 10 MB per file, 100 MB total batch and 240-second processing timeout.

Before production use
- Deploy only to a private/restricted container service with TLS.
- Store PROCESSOR_TOKEN as a secret, never in browser code.
- Add a Cloudflare Worker server-side caller with timeout, request-size controls and a staged-only destination.
- Validate against the exact live dashboard JSON schema and review the known Week 50 reconciliation exceptions.
- Do not enable any route that writes dashboard/current.json until the full staging and approval integration is tested.
