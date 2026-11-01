//! Loopback-only navigation for the embedded dashboard.

pub fn is_allowed_loopback_url(url: &str) -> bool {
    let url = url.trim();
    url.starts_with("http://127.0.0.1:") || url.starts_with("http://localhost:")
}

pub fn log_path_hint() -> String {
    if cfg!(windows) {
        if let Ok(local) = std::env::var("LOCALAPPDATA") {
            return format!("{local}\\apiripple\\data\\logs\\apiripple.log");
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        return format!("{home}/.local/share/apiripple/data/logs/apiripple.log");
    }
    "See APIRIPPLE_DATA_DIR/logs/apiripple.log in settings".into()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn allows_loopback_dashboard() {
        assert!(is_allowed_loopback_url("http://127.0.0.1:8765/"));
        assert!(is_allowed_loopback_url("http://127.0.0.1:5173/vault"));
        assert!(is_allowed_loopback_url("http://localhost:8765/api/config"));
    }

    #[test]
    fn blocks_external_urls() {
        assert!(!is_allowed_loopback_url("https://aps.autodesk.com/en/docs/foo"));
        assert!(!is_allowed_loopback_url("http://evil.example/"));
    }
}
