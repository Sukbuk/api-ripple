Plan to create an application that scrapes the APS Documentation websites (https://aps.autodesk.com/developer/documentation) weekly (cron), and provides Markdown files for each of the API pages (example: https://aps.autodesk.com/en/docs/acc/v1/reference/http/assets-assets-batch-create-POST-v2/) , ideally capturing all http endpoints, and SDK updates.
The markdown files will then feed an obsidian knowledge base vault, to facilitate queries, relationships, and references. A document wiki, and graph like database viewer would be ideal.
The tool should be able to check for diffs within the documentation, and also provide a summary of changers per interval. 
Think of configurability, resiliency, and possible enhancements. Ask clarification questions if needed. 
Open source solutions that do this are welcome to build upon. Also a dashboard will be helpful. 

Analyze the project and extend with a local dashboard, node graph visualization, extensible ontology, scrape interval management, and configuration UI (FastAPI + React/Sigma.js, SQLite graph projection).

Web UI revamp: weave-shadcn control plane, Neo4j Enterprise + NVL graph explorer, ontology v2 projection, persisted settings/schedule, and job-based long operations.

Fix `tas-sync graph push-neo4j` AuthError (Neo.ClientError.Security.Unauthorized).

Fix `tas-sync graph push-neo4j` hanging during the edge push (label-less endpoint MATCH caused full node scans).

Fix browser console errors: `/api/graph/overview` 503 and "Failed to decode downloaded font / OTS parsing error" in the web UI.

Fix dashboard controls that appeared dead: cap graph overview edge payload for NVL, wire graph filter tree, sidebar nav click composition, validate toasts.
