//! `apiripple://change/{id}` and `apiripple://today` → loopback dashboard routes.

use tauri::{AppHandle, Manager, Url};

use crate::nav::is_allowed_loopback_url;
use crate::tray::show_main_window;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DeepLinkTarget {
    Today,
    Change(u64),
}

pub fn parse_deep_link(raw: &str) -> Option<DeepLinkTarget> {
    let raw = raw.trim();
    if !raw.starts_with("apiripple://") {
        return None;
    }
    let url = Url::parse(raw).ok()?;
    if url.scheme() != "apiripple" {
        return None;
    }
    let host = url.host_str().unwrap_or("").to_lowercase();
    let path = url.path().trim_matches('/');
    match host.as_str() {
        "today" if path.is_empty() => Some(DeepLinkTarget::Today),
        "change" => path.parse().ok().map(DeepLinkTarget::Change),
        "" if path.starts_with("change/") => path
            .strip_prefix("change/")?
            .split('/')
            .next()?
            .parse()
            .ok()
            .map(DeepLinkTarget::Change),
        _ => None,
    }
}

pub fn loopback_url_for(base: &str, target: &DeepLinkTarget) -> Option<String> {
    if !is_allowed_loopback_url(base) {
        return None;
    }
    let base = base.trim_end_matches('/');
    let path = match target {
        DeepLinkTarget::Today => "/".to_string(),
        DeepLinkTarget::Change(id) => format!("/?change={id}"),
    };
    Some(format!("{base}{path}"))
}

pub fn open_deep_link(app: &AppHandle, raw: &str) -> bool {
    let Some(target) = parse_deep_link(raw) else {
        return false;
    };
    let Some(base) = crate::tray::app_base_url(app) else {
        return false;
    };
    let Some(url) = loopback_url_for(&base, &target) else {
        return false;
    };
    let Ok(parsed) = Url::parse(&url) else {
        return false;
    };
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.navigate(parsed);
    }
    show_main_window(app);
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_change_and_today() {
        assert_eq!(
            parse_deep_link("apiripple://change/42"),
            Some(DeepLinkTarget::Change(42))
        );
        assert_eq!(parse_deep_link("apiripple://today"), Some(DeepLinkTarget::Today));
    }
}
