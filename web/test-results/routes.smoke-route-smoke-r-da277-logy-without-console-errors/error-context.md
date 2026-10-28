# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: routes.smoke.spec.ts >> route smoke >> renders /ontology without console errors
- Location: e2e\routes.smoke.spec.ts:20:5

# Error details

```
Error: 404 http://127.0.0.1:18765/api/ontology/meta-graph
404 http://127.0.0.1:18765/api/ontology

expect(received).toHaveLength(expected)

Expected length: 0
Received length: 2
Received array:  ["404 http://127.0.0.1:18765/api/ontology/meta-graph", "404 http://127.0.0.1:18765/api/ontology"]
```

# Page snapshot

```yaml
- generic [ref=e2]:
  - link "Skip to main content" [ref=e3] [cursor=pointer]:
    - /url: "#main"
  - region "Notifications alt+T"
  - generic [ref=e4]:
    - banner [ref=e5]:
      - generic [ref=e6]:
        - generic [ref=e8]: APIRipple
        - navigation "breadcrumb" [ref=e11]:
          - list [ref=e12]:
            - listitem [ref=e13]:
              - link "Home" [ref=e14] [cursor=pointer]:
                - /url: /
            - listitem [ref=e15]:
              - link "Ontology" [disabled] [ref=e16]
      - generic [ref=e18]:
        - button "Open command palette" [ref=e19] [cursor=pointer]:
          - generic [ref=e20]: Ctrl K
        - button "Job tray" [ref=e21] [cursor=pointer]:
          - generic [ref=e22]: No active jobs
        - button "Notifications" [ref=e23] [cursor=pointer]
        - button "Theme and density" [ref=e24] [cursor=pointer]
        - button "Help" [ref=e25] [cursor=pointer]
    - generic [ref=e26]:
      - navigation "Primary" [ref=e27]:
        - complementary [ref=e28]:
          - generic [ref=e29]: APIRipple
          - generic [ref=e31]:
            - generic [ref=e32]:
              - paragraph [ref=e33]: Home
              - button "Home" [ref=e34]
            - generic [ref=e42]:
              - paragraph [ref=e43]: Changes
              - button "Changes" [ref=e44]
            - generic [ref=e52]:
              - paragraph [ref=e53]: Library
              - button "Library" [ref=e54]
            - generic [ref=e59]:
              - paragraph [ref=e60]: Sources
              - button "Sources" [ref=e61]
            - generic [ref=e66]:
              - paragraph [ref=e67]: Activity
              - button "Activity" [ref=e68]
              - button "Schedule" [ref=e74]
            - generic [ref=e81]:
              - paragraph [ref=e82]: Explore
              - button "Links" [ref=e83]
              - button "Search" [ref=e89]
            - generic [ref=e95]:
              - paragraph [ref=e96]: Settings
              - button "Settings" [ref=e97]
          - button "Run sync" [ref=e104] [cursor=pointer]
          - button "Collapse sidebar" [ref=e105]
      - main [ref=e108]:
        - generic [ref=e109]:
          - generic [ref=e111]:
            - heading "Ontology" [level=1] [ref=e112]
            - paragraph [ref=e113]: Advanced — entity types projected from documentation (v—).
          - generic [ref=e115]:
            - generic [ref=e116]: Node types
            - generic [ref=e119]:
              - status [ref=e120]:
                - generic [ref=e125]:
                  - paragraph [ref=e126]: Not Found
                  - paragraph [ref=e127]: HTTP 404
              - button "Retry" [ref=e128] [cursor=pointer]
```

# Test source

```ts
  1  | import { test, expect } from "@playwright/test";
  2  | 
  3  | const routes = [
  4  |   "/",
  5  |   "/vault",
  6  |   "/links",
  7  |   "/graph",
  8  |   "/cypher",
  9  |   "/ontology",
  10 |   "/changes",
  11 |   "/search",
  12 |   "/jobs",
  13 |   "/schedule",
  14 |   "/sources",
  15 |   "/settings",
  16 | ];
  17 | 
  18 | test.describe("route smoke", () => {
  19 |   for (const path of routes) {
  20 |     test(`renders ${path} without console errors`, async ({ page }) => {
  21 |       const errors: string[] = [];
  22 |       const badResponses: string[] = [];
  23 |       page.on("console", (msg) => {
  24 |         if (msg.type() === "error") errors.push(msg.text());
  25 |       });
  26 |       page.on("pageerror", (err) => errors.push(err.message));
  27 |       page.on("response", (res) => {
  28 |         const url = res.url();
  29 |         if (!url.includes("/api/")) return;
  30 |         if (res.status() >= 400) {
  31 |           badResponses.push(`${res.status()} ${url}`);
  32 |         }
  33 |       });
  34 | 
  35 |       await page.goto(path);
  36 |       await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
  37 | 
  38 |       const react185 = errors.filter((e) => e.includes("185") || e.includes("Maximum update depth"));
  39 |       expect(react185, errors.join("\n")).toHaveLength(0);
> 40 |       expect(badResponses, badResponses.join("\n")).toHaveLength(0);
     |                                                     ^ Error: 404 http://127.0.0.1:18765/api/ontology/meta-graph
  41 |     });
  42 |   }
  43 | });
  44 | 
```