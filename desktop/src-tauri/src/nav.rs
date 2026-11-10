//! Loopback-only navigation for the embedded dashboard.

pub fn is_allowed_loopback_url(url: &str) -> bool {
    let url = url.trim();
    url.starts_with("http://127.0.0.1:") || url.starts_with("http://localhost:")
}

/// The shell's own bundled pages (splash): `http://tauri.localhost` on Windows,
/// `tauri://localhost` on macOS/Linux. Blocking these blocks the first page load.
pub fn is_app_url(url: &str) -> bool {
    let Ok(parsed) = tauri::Url::parse(url.trim()) else {
        return false;
    };
    match (parsed.scheme(), parsed.host_str()) {
        ("http" | "https", Some("tauri.localhost")) => true,
        ("tauri", Some("localhost")) => true,
        ("about", _) => parsed.path() == "blank",
        _ => false,
    }
}

/// Navigations the embedded webview may perform itself; anything else opens externally.
pub fn is_allowed_in_webview(url: &str) -> bool {
    is_allowed_loopback_url(url) || is_app_url(url)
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

    #[test]
    fn allows_own_splash_page() {
        assert!(is_allowed_in_webview("http://tauri.localhost/"));
        assert!(is_allowed_in_webview("tauri://localhost/index.html"));
        assert!(!is_allowed_in_webview("http://tauri.localhost.evil.example/"));
        assert!(!is_allowed_in_webview("https://aps.autodesk.com/"));
    }
}
