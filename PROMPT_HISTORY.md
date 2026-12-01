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

Complete remaining backlog: theme toolbar + Settings Appearance, CI Playwright smoke, vault 3-pane UI, quick-open, scope editor, `run --plan`, `vault watch`, side-by-side diff, README dev workflow.

Fix dashboard controls that appeared dead: cap graph overview edge payload for NVL, wire graph filter tree, sidebar nav click composition, validate toasts.

Analyze the solution and look for potential bugs; plan to fix and improve. Produce comprehensive plans & specs in the docs folder. Add loading/progress UI (and toasts) for all waiting actions such as updating the graph and reparsing. Review the current UI and plan an upgrade to modern standards using weave-shadcn tokens, appealing to new users (skills: ui-skills, ui-ux-designer, ui-ux-pro-max, ui-visual-validator).

@docs/plan/ implement next steps in plan @docs/tasks/todo.md — P0 Safety & correctness foundation.

continue with P1 @docs/tasks/todo.md @docs/

continue with p2

@docs/tasks/todo.md @docs/plan/ analyze the plans and continue to implement p3

continue with p4

now p5

Analyze the project and plans to understand the architecture and funtionality. The functionality is not exactly working as expected. Review and critique as a second opinion. Plan to overhaul the architecture and design as needed, but still produce the same output. The tool UI should facilitate the url scraping sync, markdown files management, diff comparisons, etc. Keep feature parity, but also use the reference folder project for inpiration on the UI and markdown editing support. weave-shadcn should be the default UI components. Think critically and ask questions if needed. Create the plans only.

@docs/plan/v2/ analyze the v2 plans and start implementation

complete r3 and r4

r5 next

r6

implement r7 next @docs/tasks/todo.md

ok R8 & r9 complete

Why is the connection interupted banner keep popping up? Move it to toast, and add a notification flyout for notifications.

extend all the cards (in overview and beyond) to cover the whole viewport. to give it a more cohesive view and UI/UX. Analyze the UI to make sure it feels intuitive and modern. Therare some bugs to fix. Think critiaclly and ask quetions if needed.

UNIQUE constraint failed: page_registry.page_key — See job logs for details. (follow-up: same issues after initial page_key lookup fix)

the vault files are not found, the sync ran successfully


/ui-ux-pro-max Analyze the solution and lets plan to enhance the Vault UI. Right now the ui is clucky and unresponsive. Fix all possible bugs and improve look and feel. Create a plan in the docs folder. Ask clarifying questions if needed. Also suggest plans to improve other aspects of the UI as needed

@docs/plan/v2/16-vault-ui-enhancement.md start implementation

Implement UI/UX Polish Overhaul (doc 17): layout system, Vault CRUD + CodeMirror 6 + resizable panes, Cytoscape graph explorer, Settings vertical nav and dirty save bar.

make a visual studio build and debug profile

now create a vs solution file

finetune the graph explorer interface (horizontal toolbar, taller canvas, readable node labels, scroll zoom, scrollable filters tree, staggered tree indent, vault tree improvements, on-demand graph viewer reconfiguration: panel toggles, focus mode, view settings).

Analyze the files, functionality, UI/UX, and intent of this project. Create a comprehensive plan for fixes, improvements, and enhancements. This tool should be production ready. easy to use, and fully featured. Be inovative and agnostic. Think critically and ask clarifying questions if needed. Do your best. Create plans in @docs/plan/

analyze the v3 plans, and start implementation

M1 and M2

yes continue (OpenAPI `/api/v1`, schemathesis smoke, migrate v3 sync/reindex/verify, test fixes)

Fix vault files page: CodeMirror edit layout (line numbers inline), markdown preview rendering, persist Preview/Edit/Split tab mode between sessions.

finish m1 & 2

now complete m3 - m5

complete m3 - m6

Make the banner notifications on the overview page dismissible.

The notification flyouts are horizontally cutting off and not containing all the components.

Add a field in the setting for the neo4j password

Analyze the project to understand the functionality and architecture. Pay special attention to the .copilot/ and docs/plan folders. Professionally critique and evaluate the .copilot/ folder. The new interim name for this tool is "APIRIPPLE". Plan to implement the new branding and functionality, add all additional plans and scoping to the existing docs and plan folder, and assimilate the copilot plans into your own. The intent is a more scalable, agnostic and configurable product. For theming and UI/UX, based on the dashboard image and UI plan, plan any needed changes to the weave-shadcn library (it remains the default). Keep a holistic view; seek approval.

Start v4 implementation (A1 first commit: rename the Python package, solution and project files from tas_sync to apiripple, with a deprecated tas_sync shim).

Continue with A1 (brand module and shims, workspace migrate, web brand and storage keys, weave-shadcn brand layer and ADSK schemes, brand-lint).

analyze the current state of the project and the plans - pick up where plan v4 left off and continue implementation. If there are any gaps, propose a plan and close them. Think critically and ask clarifying questions if needed.

continue with plans v4 & prerequisites as needed

continue with implementation

complete up to a3

continue make sure to complete and update the todo checklist

push, then next steps

start a4

keep all changes on current branch, complete a4 outstanding tasks

complete weave work

continue with a5

pr merge complete

https://github.com/Sukbuk/tas-sync/pull/4/checks (and CI screenshots, then the passing run on the CI fix)

complete a4.5

weave branch is pushed

I do not what to merge the weave branch just yet. continue with w4-w8

complete the open weave items as much as you can

What needs to happen nexts

Analyze the solution and plans. Get as much implementation done as possible before the usage budget runs out. Skip steps that need my action, do as much as you can to complete the remaining tasks.

APS Postman Collections as reference. Develop a plan to implement Postman collection generation from a user selection set of API pages/endpoints. The user needs to be able to use the UI to create custom Postman collection .json files, which should include the selected API endpints, env variables, name of the collection and any ancillary data needed. Ask clarifying questions if needed.

start and complete impmentation of this plan

Self-contained desktop (Tauri) + Docker + native distribution: package APIRipple as a Tauri v2 desktop app with PyInstaller onedir sidecar, browser build flavor, debug profiles, Docker publish, native schedule install, CI/release workflows.

wholelistacally analyze the complete project and solution in it's entirety Thinking critically propose a detialed plan and proposal for further improvements, enhancements, and features. With a primary focus on UI/UX, nothing is off limits. Be an unbias 2nd opinion, only for planning, no implementation. Ask clarifying questions as needed

v6 PR2 (P1 IA + P4 setup): five-item nav (Today, Library, Sources, Explore, Settings); TodayPage with Overview KPIs, RegistryHome, Feed/History tabs; legacy redirects (inbox/changes/vault/domains/runs/schedule/jobs); /library primary vault route; Neo4j banner in Settings; default weekly schedule seed on init and migrate v4; today.journey e2e.

Implement v6 PR3 and PR4 backend: customers table and CRUD, tiered inbox, customer briefs, deadlines API/ICS, tiered weekly digest.

Implement v6 PR5 (desktop Tauri) and PR6 (BYOK Claude AI): tray poll, sync now, deep links, Obsidian URIs, notifications; Anthropic AI endpoints, Settings AI tab, brief builder draft button.

Finish v6 (sequential PRs): implement full plan P0–P6 — trust feed, Today IA, tiers/customers, briefs/deadlines, desktop, BYOK AI.

build and run the desktop version - I'm having trouble running the debugger

Analyze the desktop debugger and desktop deployment. Nothing is working, its freezing on start up. Fix it

the desktop debug profiles and tauri output app does not work and freezes on start up. Analyze and fix, ultimately I want a self contained desktop app that retains all functionality as the web app. I chose Tauri because of the tray interface. If there is another more effective approach, let me know. Ask questions if needed.

package and deploy the desktop full stack via docker, update the readme for deployment and docker config

When running the tauri app .exe a terminal window opens along with the app window. Is it possible to hide the command line interface? Or ideally, integrate it into the main window UI/UX. I would love to show/hide the cli in a discreet drawer located horizontally at the bottom of the app. It should still expose the live logging, but the user can toggle the console open and closed states. Similar to a dev tools console. Investigate and plan accordinally. For users that are not developers I do not want to intimidate them while using the app. Everything should run via the Main window, and all the dependancy processes should be descrete and managed with the main UI.

Analyze the project. I want to wrap up and finilize version 1.0.0 of this app for distribusion and alpha release. Understand the functionality and where it stands today. Identify key objectives that need to be resolved before release. I want to also clean up the repo and git to remove/resolve unecessary branches or commits. Clean up the plan and define a high level plan and roadmap for further feature implementation and support. There are still some bugs, plan to handle low hanging fruit, but also long term solutions. Ask clarifying questions if needed. Remember to think critically, for the longterm, and efficiently. Ask clarifying questions if needed.

PR created, checks failed, use MIT liscence, user installation instructions needed (keep desktop installation as simple as possible), remote updated. create a .md plan file

Analyze APIRipple and plan a provider-agnostic API coaching slide-deck feature, optionally paired with saved Postman collections and reusable uploaded PowerPoint template profiles, using the supplied corporate templates as reference.

analyze the project and plans. Continue implementation of open tasks that do not need my input

continue

continue with alpha implementation. Additionally for the sync scheduling, create a UI/UX component for date & time/cron scheduling. Update weave-shadcn components if needed

continue with the plans and pick up with the next implementation steps

Analyze the project. For the AI/Claude implementation; instead of using an API key, open a Claude Code CLI provider for corporate SSO users, with custom task system prompts, token-efficient evidence bundling, MCP prompt parity, and Settings/UI wiring (implementation per Corporate Claude AI plan).

analyze the plans, implement what is next

continue

analyze plans and continue implementation

Ok next phase of implementation

Prioritize ROADMAP §9 C1–C5 (API coaching slide decks) and implement: python-pptx renderer, template profiles, outline/export APIs, feature flag, Library UI.

Complete as much as the next phases as you can without my help (alpha backlog: U1/R3/R7/U3 vault picker/D4 pilot plan, navigation e2e, release CI gate).

(Screenshot of failing CI checks on PR #13 "Feat/ai improvements" — fix them.)

CI tests passed. PR & merge complete.

What are the next implementation steps / continue with critical path (v1.0.0-alpha.1 T/U/R: T2 reclassify rehearsal, T6 gate tests, U3 first-run e2e).

continue with next steps

do what you can

Time to wrap up all the low hanging tasks and implement as much as you can for the outstanding todo tasks

Lets add a feature in the tas-sync to "Push Updates"/"Update bundle" to the aps-platform-solutions project. Which should require a repo folder location as a required setting, along with other requirements. I want a UI interface originating from the tas-sync - which should be considered the 'control center' for the data pipeline. If needed make changes to aps-platform-solutions project or _TAS. Plan first, and update the plan docs for appropriate project/repos. Think critically and be creative, follow the predefined patterns and architecture, ask clarification questions if needed.

Analyze the project and plans. I want to create a functionality that automatically scans existing domains and adds new sources based on new findings. Is this possible? If so, plan to implementat, or critiaclly think about a solution, ask clarify questions if needed. I want to be able to toggle this feature for each domain I add. I don't want the crawler to have free rein, but also want to be able to control the bounds. Make it make sense,

complete as much as you can for each phase as possible, make decisions as needed.
