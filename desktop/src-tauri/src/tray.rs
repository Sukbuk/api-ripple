use std::path::{Path, PathBuf};

use reqwest::blocking::Client;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager};
use tauri_plugin_autostart::ManagerExt;
use tauri_plugin_opener::OpenerExt;

use crate::nav::log_path_hint;
use crate::AppState;

pub const TRAY_ID: &str = "main";

pub fn install_tray(app: &AppHandle) -> tauri::Result<()> {
    let open_i = MenuItem::with_id(app, "tray-open", "Open", true, None::<&str>)?;
    let browser_i = MenuItem::with_id(app, "tray-browser", "Open in browser", true, None::<&str>)?;
    let sync_i = MenuItem::with_id(app, "tray-sync", "Sync now", true, None::<&str>)?;
    let vault_i = MenuItem::with_id(app, "tray-vault", "Open vault folder", true, None::<&str>)?;
    let obsidian_i = MenuItem::with_id(
        app,
        "tray-obsidian",
        "Open vault in Obsidian",
        true,
        None::<&str>,
    )?;
    let autostart_i = MenuItem::with_id(
        app,
        "tray-autostart",
        "Start at login",
        true,
        None::<&str>,
    )?;
    let sep = PredefinedMenuItem::separator(app)?;
    let quit_i = MenuItem::with_id(app, "tray-quit", "Quit", true, None::<&str>)?;
    let menu = Menu::with_items(
        app,
        &[
            &open_i,
            &browser_i,
            &sync_i,
            &vault_i,
            &obsidian_i,
            &autostart_i,
            &sep,
            &quit_i,
        ],
    )?;

    let icon = app
        .default_window_icon()
        .cloned()
        .ok_or_else(|| std::io::Error::new(std::io::ErrorKind::NotFound, "missing tray icon"))?;

    TrayIconBuilder::with_id(TRAY_ID)
        .icon(icon)
        .menu(&menu)
        .tooltip("APIRipple")
        // Menu events fire on the UI thread; anything that talks to the backend goes to a worker.
        .on_menu_event(|app, event| match event.id().as_ref() {
            "tray-open" => show_main_window(app),
            "tray-browser" => off_ui_thread(app, open_in_browser),
            "tray-sync" => off_ui_thread(app, trigger_sync_now),
            "tray-vault" => off_ui_thread(app, open_vault_folder),
            "tray-obsidian" => off_ui_thread(app, |app| open_vault_in_obsidian(app, None)),
            "tray-autostart" => toggle_autostart(app),
            "tray-quit" => app.exit(0),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_main_window(tray.app_handle());
            }
        })
        .build(app)?;

    Ok(())
}

fn off_ui_thread(app: &AppHandle, action: impl FnOnce(&AppHandle) + Send + 'static) {
    let app = app.clone();
    std::thread::spawn(move || action(&app));
}

pub fn show_main_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.set_focus();
    }
}

pub fn app_base_url(app: &AppHandle) -> Option<String> {
    let state = app.try_state::<AppState>()?;
    let url = state.app_url.lock().ok()?.clone();
    url
}

pub fn set_tray_tooltip(app: &AppHandle, tooltip: &str) {
    if let Some(tray) = app.tray_by_id(TRAY_ID) {
        let _ = tray.set_tooltip(Some(tooltip));
    }
}

fn open_in_browser(app: &AppHandle) {
    let Some(url) = app_base_url(app) else {
        return;
    };
    let _ = app.opener().open_url(&url, None::<&str>);
}

fn open_vault_folder(app: &AppHandle) {
    let Some(base) = app_base_url(app) else {
        return;
    };
    let Some(path) = fetch_vault_dir(&base) else {
        return;
    };
    let _ = app.opener().open_path(path.to_string_lossy(), None::<&str>);
}

fn trigger_sync_now(app: &AppHandle) {
    let Some(base) = app_base_url(app) else {
        return;
    };
    let url = format!("{}api/jobs", base.trim_end_matches('/'));
    let client = Client::builder()
        .timeout(std::time::Duration::from_secs(10))
        .build();
    let Ok(client) = client else {
        return;
    };
    let body = serde_json::json!({"kind": "sync", "params": {"trigger": "desktop-tray"}});
    match client
        .post(url)
        .header("content-type", "application/json")
        .json(&body)
        .send()
    {
        Ok(resp) if resp.status().is_success() => show_main_window(app),
        Ok(resp) => eprintln!("tray sync failed: HTTP {}", resp.status()),
        Err(err) => eprintln!("tray sync failed: {err}"),
    }
}

pub fn open_vault_in_obsidian(app: &AppHandle, note_path: Option<&str>) {
    let Some(base) = app_base_url(app) else {
        return;
    };
    let Some(vault_dir) = fetch_vault_dir(&base) else {
        return;
    };
    let Some(uri) = obsidian_open_uri(&vault_dir, note_path) else {
        return;
    };
    let _ = app.opener().open_url(uri, None::<&str>);
}

pub fn obsidian_open_uri(vault_dir: &Path, note_path: Option<&str>) -> Option<String> {
    let vault_name = vault_dir.file_name()?.to_string_lossy();
    let mut uri = format!(
        "obsidian://open?vault={}&",
        urlencoding::encode(&vault_name)
    );
    if let Some(rel) = note_path.filter(|p| !p.is_empty()) {
        let file = rel.replace('\\', "/");
        uri.push_str(&format!("file={}", urlencoding::encode(&file)));
    }
    Some(uri)
}

fn fetch_vault_dir(base_url: &str) -> Option<PathBuf> {
    let url = format!("{}api/config", base_url.trim_end_matches('/'));
    let client = Client::builder()
        .timeout(std::time::Duration::from_secs(3))
        .build()
        .ok()?;
    let json: serde_json::Value = client.get(url).send().ok()?.json().ok()?;
    json.get("settings")
        .and_then(|s| s.get("vault_dir"))
        .or_else(|| json.get("vault_dir"))
        .and_then(|value| value.as_str())
        .map(PathBuf::from)
}

fn toggle_autostart(app: &AppHandle) {
    let autolaunch = app.autolaunch();
    let result = if autolaunch.is_enabled().unwrap_or(false) {
        autolaunch.disable()
    } else {
        autolaunch.enable()
    };
    if let Err(err) = result {
        eprintln!("autostart toggle failed: {err} (logs: {})", log_path_hint());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn obsidian_uri_includes_vault_and_file() {
        let uri = obsidian_open_uri(Path::new("/data/My Vault"), Some("APS/Note.md")).unwrap();
        assert!(uri.starts_with("obsidian://open?vault="));
        assert!(uri.contains("file=APS%2FNote.md"));
    }
}
