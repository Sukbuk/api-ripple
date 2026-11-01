use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

use reqwest::blocking::Client;
use tauri::{AppHandle, Manager};

const READY_PREFIX: &str = "APIRIPPLE_READY port=";
const DEFAULT_PORT: u16 = 8765;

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
    let line = line.trim();
    if !line.starts_with(READY_PREFIX) {
        return None;
    }
    line.strip_prefix(READY_PREFIX)?.trim().parse().ok()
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

pub fn loopback_healthz(port: u16) -> bool {
    let url = format!("http://127.0.0.1:{port}/healthz");
    Client::builder()
        .timeout(Duration::from_millis(500))
        .build()
        .ok()
        .and_then(|client| client.get(url).send().ok())
        .is_some_and(|response| response.status().is_success())
}

pub fn resolve_backend_url(app: &AppHandle) -> Result<String, String> {
    #[cfg(debug_assertions)]
    if let Ok(url) = std::env::var("APIRIPPLE_DESKTOP_URL") {
        let url = url.trim();
        if !url.is_empty() {
            if !crate::nav::is_allowed_loopback_url(url) {
                return Err(format!("APIRIPPLE_DESKTOP_URL must be a loopback URL, got {url}"));
            }
            return Ok(url.to_string());
        }
    }

    if loopback_healthz(DEFAULT_PORT) {
        return Ok(format!("http://127.0.0.1:{DEFAULT_PORT}/"));
    }

    let (handle, port) = spawn_sidecar(app)?;
    {
        let state = app.state::<crate::AppState>();
        *state.backend.lock().map_err(|_| "backend lock poisoned")? = Some(handle);
    }
    Ok(format!("http://127.0.0.1:{port}/"))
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
    let backend_dir = resource.join("backend");
    #[cfg(windows)]
    let exe = backend_dir.join("apiripple.exe");
    #[cfg(not(windows))]
    let exe = backend_dir.join("apiripple");
    if !exe.is_file() {
        return Err(format!("Sidecar binary missing at {}", exe.display()));
    }
    Ok((exe, vec![]))
}

fn spawn_sidecar(app: &AppHandle) -> Result<(BackendHandle, u16), String> {
    let (program, mut args) = sidecar_program(app)?;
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
    let mut child = {
        let mut cmd = Command::new(program);
        cmd.args(args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        cmd.spawn().map_err(|e| e.to_string())?
    };
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "sidecar stdout unavailable".to_string())?;
    let port = wait_for_ready(stdout, Duration::from_secs(45))?;
    Ok((BackendHandle { child }, port))
}

fn wait_for_ready(stdout: impl std::io::Read + Send + 'static, timeout: Duration) -> Result<u16, String> {
    let reader = BufReader::new(stdout);
    let (tx, rx) = mpsc::channel();
    thread::spawn(move || {
        for line in reader.lines().map_while(Result::ok) {
            if let Some(port) = parse_ready_line(&line) {
                let _ = tx.send(Ok(port));
                return;
            }
        }
        let _ = tx.send(Err("sidecar exited before READY".into()));
    });
    let deadline = Instant::now() + timeout;
    let remaining = deadline.saturating_duration_since(Instant::now());
    if remaining.is_zero() {
        return Err("timed out waiting for sidecar READY".into());
    }
    match rx.recv_timeout(remaining) {
        Ok(result) => result,
        Err(mpsc::RecvTimeoutError::Timeout) => {
            Err("timed out waiting for sidecar READY".into())
        }
        Err(mpsc::RecvTimeoutError::Disconnected) => Err("sidecar stdout closed".into()),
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
    fn split_command_keeps_quoted_paths() {
        assert_eq!(
            split_command(r#""C:\My Repos\.venv\Scripts\python.exe" -m apiripple.cli"#),
            vec![r"C:\My Repos\.venv\Scripts\python.exe", "-m", "apiripple.cli"]
        );
        assert_eq!(split_command("python  -m apiripple.cli "), vec!["python", "-m", "apiripple.cli"]);
        assert!(split_command("   ").is_empty());
    }
}
