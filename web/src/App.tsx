import { useCallback, useEffect, useState } from "react";
import GraphView from "./GraphView";

type Tab = "dashboard" | "graph" | "schedule" | "config";

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) throw new Error(`${res.status} ${path}`);
  return res.json() as Promise<T>;
}

export default function App() {
  const [tab, setTab] = useState<Tab>("dashboard");
  const [dashboard, setDashboard] = useState<Record<string, unknown> | null>(null);
  const [graph, setGraph] = useState<{ nodes: []; edges: [] } | null>(null);
  const [schedule, setSchedule] = useState({
    mode: "interval",
    interval_minutes: 10080,
    cron: "0 3 * * 1",
    enabled: false,
  });
  const [config, setConfig] = useState<{
    settings: Record<string, unknown>;
    sources: { id: string; title: string; enabled: boolean }[];
  } | null>(null);
  const [graphType, setGraphType] = useState("");

  const loadDashboard = useCallback(async () => {
    setDashboard(await api("/api/dashboard"));
  }, []);

  const loadGraph = useCallback(async () => {
    const q = graphType ? `?type=${encodeURIComponent(graphType)}&limit=400` : "?limit=400";
    setGraph(await api(`/api/graph${q}`));
  }, [graphType]);

  const loadSchedule = useCallback(async () => {
    setSchedule(await api("/api/schedule"));
  }, []);

  const loadConfig = useCallback(async () => {
    setConfig(await api("/api/config"));
  }, []);

  useEffect(() => {
    if (tab === "dashboard") loadDashboard();
    if (tab === "graph") loadGraph();
    if (tab === "schedule") loadSchedule();
    if (tab === "config") loadConfig();
  }, [tab, loadDashboard, loadGraph, loadSchedule, loadConfig]);

  return (
    <div className="layout">
      <nav>
        <h2>tas-sync</h2>
        {(["dashboard", "graph", "schedule", "config"] as Tab[]).map((t) => (
          <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </nav>
      <main>
        {tab === "dashboard" && dashboard && (
          <div className="panel">
            <h3>Overview</h3>
            <p>
              Pages: {String(dashboard.pages)} | Entities: {String(dashboard.entities)} | Edges:{" "}
              {String(dashboard.edges)}
            </p>
            <button onClick={() => api("/api/runs", { method: "POST" }).then(loadDashboard)}>
              Run sync now
            </button>
            <button onClick={() => api("/api/graph/rebuild", { method: "POST" }).then(loadDashboard)}>
              Rebuild graph
            </button>
            <table>
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Pages</th>
                </tr>
              </thead>
              <tbody>
                {(dashboard.by_api as { source_id: string; n: number }[]).slice(0, 15).map((row) => (
                  <tr key={row.source_id}>
                    <td>{row.source_id}</td>
                    <td>{row.n}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "graph" && (
          <div className="panel">
            <h3>Graph explorer</h3>
            <select value={graphType} onChange={(e) => setGraphType(e.target.value)}>
              <option value="">All types (LOD)</option>
              <option value="Api">Api</option>
              <option value="Endpoint">Endpoint</option>
              <option value="Scope">Scope</option>
              <option value="Guide">Guide</option>
            </select>
            <button onClick={loadGraph}>Refresh</button>
            <GraphView data={graph} />
          </div>
        )}

        {tab === "schedule" && (
          <div className="panel">
            <h3>Schedule</h3>
            <label>
              Enabled
              <input
                type="checkbox"
                checked={schedule.enabled}
                onChange={(e) => setSchedule({ ...schedule, enabled: e.target.checked })}
              />
            </label>
            <label>
              Interval (minutes)
              <input
                type="number"
                value={schedule.interval_minutes}
                onChange={(e) =>
                  setSchedule({ ...schedule, interval_minutes: Number(e.target.value), mode: "interval" })
                }
              />
            </label>
            <button
              onClick={() =>
                api("/api/schedule", {
                  method: "PUT",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify(schedule),
                }).then(loadSchedule)
              }
            >
              Save schedule
            </button>
            <p>Next run: {schedule.next_run_time ?? "—"}</p>
          </div>
        )}

        {tab === "config" && config && (
          <div className="panel">
            <h3>Configuration</h3>
            <p>Max concurrency: {String(config.settings.max_concurrency)}</p>
            <p>Requests/sec: {String(config.settings.requests_per_second)}</p>
            <table>
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Enabled</th>
                </tr>
              </thead>
              <tbody>
                {config.sources.map((s) => (
                  <tr key={s.id}>
                    <td>{s.title}</td>
                    <td>{s.enabled ? "yes" : "no"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </div>
  );
}
