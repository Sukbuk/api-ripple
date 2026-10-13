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

Analyze the solution and look for potential bugs; plan to fix and improve. Produce comprehensive plans & specs in the docs folder. Add loading/progress UI (and toasts) for all waiting actions such as updating the graph and reparsing. Review the current UI and plan an upgrade to modern standards using weave-shadcn tokens, appealing to new users (skills: ui-skills, ui-ux-designer, ui-ux-pro-max, ui-visual-validator).

@docs/plan/ implement next steps in plan @docs/tasks/todo.md — P0 Safety & correctness foundation.

continue with P1 @docs/tasks/todo.md @docs/

continue with p2

@docs/tasks/todo.md @docs/plan/ analyze the plans and continue to implement p3

continue with p4

now p5
