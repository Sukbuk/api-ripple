use std::io::{BufRead, BufReader};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

use reqwest::blocking::Client;
use tauri::{AppHandle, Manager};

use crate::shell_log::{drain_stderr_to_log, ShellLogBuffer};

const READY_PREFIX: &str = "APIRIPPLE_READY port=";
const DEFAULT_PORT: u16 = 8765;
const READY_TIMEOUT: Duration = Duration::from_secs(60);
/// Dev servers started by a VS Code preLaunch task or compound may still be booting.
const DEV_URL_TIMEOUT: Duration = Duration::from_secs(120);

pub struct BackendHandle {
    child: Child,
}

impl BackendHandle {
    pub fn shutdown(mut self) {
        drop(self.child.stdin.take());
        let deadline = Instant::now() + Duration::from_secs(15);
        while Instant::now() < deadline {
            match self.child.try_wait() {
                Ok(Some(_)) => return,
                Ok(None) => thread::sleep(Duration::from_millis(200)),
                Err(_) => break,
            }
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

pub fn parse_ready_line(line: &str) -> Option<u16> {
    line.trim().strip_prefix(READY_PREFIX)?.trim().parse().ok()
}

/// Whitespace split that keeps double-quoted segments together, so a venv path with spaces works.
pub fn split_command(raw: &str) -> Vec<String> {
    let mut parts = Vec::new();
    let mut current = String::new();
    let mut in_quotes = false;
    let mut has_token = false;
    for ch in raw.chars() {
        match ch {
            '"' => {
                in_quotes = !in_quotes;
                has_token = true;
            }
            c if c.is_whitespace() && !in_quotes => {
                if has_token {
                    parts.push(std::mem::take(&mut current));
                    has_token = false;
                }
            }
            c => {
                current.push(c);
                has_token = true;
            }
        }
    }
    if has_token {
        parts.push(current);
    }
    parts
}

fn loopback_port_open(port: u16) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    TcpStream::connect_timeout(&addr, Duration::from_millis(100)).is_ok()
}

fn http_ok(url: &str, timeout: Duration) -> bool {
    Client::builder()
        .timeout(timeout)
        .build()
        .ok()
        .and_then(|client| client.get(url).send().ok())
        .is_some_and(|response| response.status().is_success())
}

pub fn loopback_healthz(port: u16) -> bool {
    // A TCP probe first keeps the common "nothing listening" case to ~100ms.
    loopback_port_open(port)
        && http_ok(&format!("http://127.0.0.1:{port}/healthz"), Duration::from_millis(800))
}

fn wait_for_http(url: &str, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if http_ok(url, Duration::from_secs(2)) {
            return true;
        }
        thread::sleep(Duration::from_millis(250));
    }
    false
}

/// Debug builds only: `--desktop-url <url>` (reliable under any debugger) or
/// `APIRIPPLE_DESKTOP_URL`. Points the webview at an already-running server
/// (Vite on :5173, the sandbox on :8766) instead of spawning a sidecar.
fn dev_desktop_url() -> Option<String> {
    if !cfg!(debug_assertions) {
        return None;
    }
    let mut args = std::env::args();
    while let Some(arg) = args.next() {
        if arg == "--desktop-url" {
            return args.next();
        }
        if let Some(value) = arg.strip_prefix("--desktop-url=") {
            return Some(value.to_string());
        }
    }
    std::env::var("APIRIPPLE_DESKTOP_URL")
        .ok()
        .filter(|v| !v.trim().is_empty())
}

pub fn resolve_backend_url(app: &AppHandle) -> Result<String, String> {
    if let Some(url) = dev_desktop_url() {
        let url = url.trim().to_string();
        if !crate::nav::is_allowed_loopback_url(&url) {
            return Err(format!("desktop URL must be a loopback URL, got {url}"));
        }
        if !wait_for_http(&url, DEV_URL_TIMEOUT) {
            return Err(format!(
                "{url} did not respond within {DEV_URL_TIMEOUT:?}. Start the dev server first."
            ));
        }
        return Ok(url);
    }

    #[cfg(debug_assertions)]
    if loopback_healthz(DEFAULT_PORT) {
        eprintln!("Using the API already running on port {DEFAULT_PORT}");
        return Ok(format!("http://127.0.0.1:{DEFAULT_PORT}/"));
    }

    let shell_log = app.state::<crate::AppState>().shell_log.clone();
    let (handle, port) = spawn_sidecar(app, shell_log)?;
    {
        let state = app.state::<crate::AppState>();
        *state.backend.lock().map_err(|_| "backend lock poisoned")? = Some(handle);
    }
    Ok(format!("http://127.0.0.1:{port}/"))
}

/// Walk parents from `start` until `pyproject.toml` is found (source checkout root).
pub fn find_repo_root(start: &Path) -> Option<PathBuf> {
    start
        .ancestors()
        .find(|dir| dir.join("pyproject.toml").is_file())
        .map(Path::to_path_buf)
}

/// Dev-only: `.venv` Python module sidecar when no frozen backend is staged.
pub fn dev_source_sidecar_in_repo(repo: &Path) -> Option<(PathBuf, Vec<String>)> {
    #[cfg(windows)]
    let py = repo.join(".venv").join("Scripts").join("python.exe");
    #[cfg(not(windows))]
    let py = repo.join(".venv").join("bin").join("python");
    py.is_file()
        .then(|| (py, vec!["-m".into(), "apiripple.cli".into()]))
}

fn exe_repo_root() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    find_repo_root(exe.parent()?)
}

fn sidecar_program(app: &AppHandle) -> Result<(PathBuf, Vec<String>), String> {
    if let Ok(raw) = std::env::var("APIRIPPLE_SIDECAR_CMD") {
        let parts = split_command(&raw);
        if parts.is_empty() {
            return Err("APIRIPPLE_SIDECAR_CMD is empty".into());
        }
        return Ok((PathBuf::from(&parts[0]), parts[1..].to_vec()));
    }
    let resource = app.path().resource_dir().map_err(|e| e.to_string())?;
    let exe_name = if cfg!(windows) { "apiripple.exe" } else { "apiripple" };
    let exe = resource.join("backend").join(exe_name);
    if exe.is_file() {
        return Ok((exe, vec![]));
    }
    if cfg!(debug_assertions) {
        if let Some(dev) = exe_repo_root().and_then(|repo| dev_source_sidecar_in_repo(&repo)) {
            eprintln!("Using dev sidecar {} (no frozen backend staged)", dev.0.display());
            return Ok(dev);
        }
    }
    Err(format!(
        "Backend binary missing at {}. Build with `python packaging/build.py --flavor window`.",
        exe.display()
    ))
}

/// Sidecar stderr is piped into app_log_dir/sidecar-stderr.log and an in-memory tail for startup errors.
fn sidecar_stderr_log_path(app: &AppHandle) -> Option<PathBuf> {
    app.path()
        .app_log_dir()
        .ok()
        .map(|dir| dir.join("sidecar-stderr.log"))
}

fn spawn_sidecar(app: &AppHandle, shell_log: ShellLogBuffer) -> Result<(BackendHandle, u16), String> {
    let (program, mut args) = sidecar_program(app)?;
    let is_python = program
        .file_stem()
        .is_some_and(|stem| stem.eq_ignore_ascii_case("python"));
    if is_python {
        // Piped stdout is block-buffered unless Python runs unbuffered; READY would never arrive.
        args.insert(0, "-u".into());
    }
    args.extend([
        "serve".into(),
        "--headless".into(),
        "--host".into(),
        "127.0.0.1".into(),
        "--port".into(),
        "0".into(),
        "--emit-ready".into(),
        "--exit-on-stdin-eof".into(),
        "--parent-pid".into(),
        std::process::id().to_string(),
    ]);
    let mut cmd = Command::new(&program);
    cmd.args(&args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .env("APIRIPPLE_LOG_STDERR", "1");
    if is_python {
        cmd.env("PYTHONUNBUFFERED", "1");
        // Source checkout: run from the repo root so `.env` and `config/` resolve as in the web app.
        if let Some(repo) = exe_repo_root() {
            cmd.current_dir(repo);
        }
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    let mut child = cmd
        .spawn()
        .map_err(|e| format!("failed to start {}: {e}", program.display()))?;
    if let Some(stderr) = child.stderr.take() {
        drain_stderr_to_log(stderr, sidecar_stderr_log_path(app), shell_log.clone());
    }
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "sidecar stdout unavailable".to_string())?;
    match wait_for_ready(stdout, READY_TIMEOUT, shell_log) {
        Ok(port) => Ok((BackendHandle { child }, port)),
        Err(err) => {
            let _ = child.kill();
            let _ = child.wait();
            Err(err)
        }
    }
}

/// Reads stdout until READY, then keeps draining it for the sidecar's lifetime:
/// an unread pipe fills up and blocks the backend on its next `print`.
fn wait_for_ready(
    stdout: impl std::io::Read + Send + 'static,
    timeout: Duration,
    shell_log: ShellLogBuffer,
) -> Result<u16, String> {
    let (tx, rx) = mpsc::channel();
    thread::spawn(move || {
        let mut lines = BufReader::new(stdout).lines();
        let port = lines.by_ref().map_while(Result::ok).find_map(|line| {
            let port = parse_ready_line(&line);
            if port.is_none() {
                shell_log.push_line(line);
            }
            port
        });
        let _ = tx.send(port.ok_or_else(|| "backend exited before it was ready".to_string()));
        for line in lines.map_while(Result::ok) {
            shell_log.push_line(line);
        }
    });
    match rx.recv_timeout(timeout) {
        Ok(result) => result,
        Err(mpsc::RecvTimeoutError::Timeout) => {
            Err(format!("backend did not report ready within {timeout:?}"))
        }
        Err(mpsc::RecvTimeoutError::Disconnected) => Err("backend stdout closed".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_ready() {
        assert_eq!(parse_ready_line("APIRIPPLE_READY port=8765"), Some(8765));
        assert_eq!(parse_ready_line("noise"), None);
    }

    #[test]
    fn find_repo_root_from_target_debug() {
        let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        let root = find_repo_root(&manifest.join("target").join("debug")).expect("repo root");
        assert!(root.join("pyproject.toml").is_file());
    }

    #[test]
    fn closed_port_healthz_is_fast() {
        let start = Instant::now();
        assert!(!loopback_healthz(19_999));
        assert!(start.elapsed() < Duration::from_secs(1));
    }

    #[test]
    fn split_command_keeps_quoted_paths() {
        assert_eq!(
            split_command(r#""C:\My Repos\.venv\Scripts\python.exe" -m apiripple.cli"#),
            vec![r"C:\My Repos\.venv\Scripts\python.exe", "-m", "apiripple.cli"]
        );
        assert_eq!(split_command("python  -m apiripple.cli "), vec!["python", "-m", "apiripple.cli"]);
        assert!(split_command("   ").is_empty());
    }
}
