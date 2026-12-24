---
name: jobs
description: "Background job processing and tracking system for OpenClaw operations (API on port 18791). Use when queuing jobs or checking job status."
---

# Jobs

Type: http-api
Status: running
Port: 18791

## Overview

Background job processing and tracking system for OpenClaw operations.

## Usage

```bash
# List jobs
curl http://127.0.0.1:18791/api/jobs
```

## Dependencies

- sqlite3

## Service Info

- **Name:** jobs
- **Type:** http-api
- **Status:** running
- **Port:** 18791
- **Path:** /Users/matthew/.openclaw/workspace/jobs
- **Discovered:** 2026-02-09T18:51:35.976Z
