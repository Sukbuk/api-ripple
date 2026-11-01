use std::path::PathBuf;

use reqwest::blocking::Client;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager};
use tauri_plugin_autostart::ManagerExt;
use tauri_plugin_opener::OpenerExt;

use crate::nav::log_path_hint;
use crate::AppState;

pub fn install_tray(app: &AppHandle) -> tauri::Result<()> {
    let open_i = MenuItem::with_id(app, "tray-open", "Open", true, None::<&str>)?;
    let browser_i = MenuItem::with_id(app, "tray-browser", "Open in browser", true, None::<&str>)?;
    let vault_i = MenuItem::with_id(app, "tray-vault", "Open vault folder", true, None::<&str>)?;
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
            &vault_i,
            &autostart_i,
            &sep,
            &quit_i,
        ],
    )?;

    let icon = app
        .default_window_icon()
        .cloned()
        .ok_or_else(|| {
            std::io::Error::new(std::io::ErrorKind::NotFound, "missing tray icon")
        })?;

    TrayIconBuilder::new()
        .icon(icon)
        .menu(&menu)
        .tooltip("APIRipple")
        .on_menu_event(|app, event| match event.id().as_ref() {
            "tray-open" => show_main_window(app),
            "tray-browser" => open_in_browser(app),
            "tray-vault" => open_vault_folder(app),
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

fn show_main_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn app_base_url(app: &AppHandle) -> Option<String> {
    let state = app.try_state::<AppState>()?;
    let url = state.app_url.lock().ok()?.clone();
    url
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

fn fetch_vault_dir(base_url: &str) -> Option<PathBuf> {
    let url = format!("{}api/config", base_url.trim_end_matches('/'));
    let client = Client::builder()
        .timeout(std::time::Duration::from_secs(3))
        .build()
        .ok()?;
    let json: serde_json::Value = client.get(url).send().ok()?.json().ok()?;
    json.get("vault_dir")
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
