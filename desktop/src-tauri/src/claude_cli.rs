use std::path::PathBuf;
use std::process::Command;

#[derive(serde::Serialize)]
pub struct ClaudeCliProbe {
    pub available: bool,
    pub path: Option<String>,
    pub version: Option<String>,
}

fn candidate_paths() -> Vec<PathBuf> {
    let mut out = Vec::new();
    if let Ok(home) = std::env::var("USERPROFILE") {
        out.push(
            PathBuf::from(home)
                .join("AppData")
                .join("Local")
                .join("Programs")
                .join("claude")
                .join("claude.exe"),
        );
    }
    out
}

fn resolve_cli() -> Option<PathBuf> {
    if let Ok(raw) = std::env::var("APIRIPPLE_CLAUDE_CLI") {
        let path = PathBuf::from(raw);
        if path.is_file() {
            return Some(path);
        }
    }
    if let Some(name) = std::env::split_paths(&std::env::var_os("PATH")?).next() {
        let _ = name;
    }
    if let Ok(path_var) = std::env::var("PATH") {
        for segment in std::env::split_paths(&path_var) {
            let candidate = segment.join(if cfg!(windows) { "claude.exe" } else { "claude" });
            if candidate.is_file() {
                return Some(candidate);
            }
        }
    }
    candidate_paths().into_iter().find(|p| p.is_file())
}

#[tauri::command]
pub fn detect_claude_cli() -> ClaudeCliProbe {
    let Some(path) = resolve_cli() else {
        return ClaudeCliProbe {
            available: false,
            path: None,
            version: None,
        };
    };
    let output = Command::new(&path).arg("--version").output().ok();
    let (available, version) = match output {
        Some(out) if out.status.success() => {
            let text = String::from_utf8_lossy(&out.stdout);
            let ver = text.trim().to_string();
            (!ver.is_empty(), Some(ver))
        }
        _ => (false, None),
    };
    ClaudeCliProbe {
        available,
        path: Some(path.to_string_lossy().into_owned()),
        version,
    }
}
