use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use reqwest::blocking::Client;
use tauri::AppHandle;
use tauri_plugin_notification::NotificationExt;

use crate::tray::{app_base_url, set_tray_tooltip};

static LAST_NEEDS_REVIEW: AtomicU64 = AtomicU64::new(u64::MAX);

pub fn start_tray_poll(app: AppHandle) {
    std::thread::spawn(move || {
        let client = match Client::builder().timeout(Duration::from_secs(8)).build() {
            Ok(c) => c,
            Err(err) => {
                eprintln!("tray poll client: {err}");
                return;
            }
        };
        loop {
            std::thread::sleep(Duration::from_secs(60));
            poll_once(&app, &client);
        }
    });
}

fn poll_once(app: &AppHandle, client: &Client) {
    let Some(base) = app_base_url(app) else {
        return;
    };
    let count = fetch_inbox_count(client, &base).unwrap_or(0);
    let label = if count == 1 {
        "1 item needs review".to_string()
    } else {
        format!("{count} items need review")
    };
    set_tray_tooltip(app, &format!("APIRipple — {label}"));
    let prev = LAST_NEEDS_REVIEW.swap(count, Ordering::SeqCst);
    if prev != u64::MAX && count > prev {
        let delta = count - prev;
        let body = if delta == 1 {
            "1 new item needs review".to_string()
        } else {
            format!("{delta} new items need review")
        };
        let _ = app
            .notification()
            .builder()
            .title("APIRipple")
            .body(body)
            .show();
    }
}

fn fetch_inbox_count(client: &Client, base: &str) -> Option<u64> {
    let root = base.trim_end_matches('/');
    let tier_url = format!("{root}/api/inbox?status=open&tier=needs_review&limit=1");
    if let Some(total) = inbox_total(client, &tier_url) {
        return Some(total);
    }
    let open_url = format!("{root}/api/inbox?status=open&limit=1");
    inbox_total(client, &open_url)
}

fn inbox_total(client: &Client, url: &str) -> Option<u64> {
    let json: serde_json::Value = client.get(url).send().ok()?.json().ok()?;
    json.get("total").and_then(|v| v.as_u64())
}
