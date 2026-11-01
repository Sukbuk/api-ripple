pub mod nav;
pub mod sidecar;
pub mod tray;

use std::sync::Mutex;

use nav::log_path_hint;
use sidecar::{resolve_backend_url, BackendHandle};
use tauri::{AppHandle, Manager, Url};
use tauri_plugin_opener::OpenerExt;
use tray::install_tray;

const AUTOSTART_HIDDEN_ARG: &str = "--hidden";

pub struct AppState {
    pub backend: Mutex<Option<BackendHandle>>,
    pub app_url: Mutex<Option<String>>,
}

fn start_backend(app: &AppHandle) {
    let window = app.get_webview_window("main");
    let result = resolve_backend_url(app).and_then(|url| {
        let parsed = Url::parse(&url).map_err(|e| format!("invalid backend url {url}: {e}"))?;
        Ok((url, parsed))
    });
    match result {
        Ok((url, parsed)) => {
            if let Ok(mut guard) = app.state::<AppState>().app_url.lock() {
                *guard = Some(url.clone());
            }
            // CI's bundle smoke reads this line to find the backend port.
            eprintln!("APIRIPPLE_SHELL_URL {url}");
            if let Some(window) = window {
                let _ = window.navigate(parsed);
            }
        }
        Err(err) => {
            let message = format!(
                "Failed to start APIRipple.\n{err}\n\nLogs:\n{}",
                log_path_hint()
            );
            eprintln!("{message}");
            if let Some(window) = window {
                let _ = window.eval(format!(
                    "document.body.innerHTML = '<pre>' + {} + '</pre>';",
                    serde_json::to_string(&message).unwrap_or_default()
                ));
                let _ = window.show();
            }
        }
    }
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacosLauncher::LaunchAgent,
            Some(vec![AUTOSTART_HIDDEN_ARG]),
        ))
        .plugin(
            tauri::plugin::Builder::<tauri::Wry, ()>::new("nav-guard")
                .on_navigation(|webview, url| {
                    let nav_str = url.as_str();
                    if nav::is_allowed_loopback_url(nav_str) {
                        return true;
                    }
                    let _ = webview
                        .app_handle()
                        .opener()
                        .open_url(nav_str, None::<&str>);
                    false
                })
                .build(),
        )
        .manage(AppState {
            backend: Mutex::new(None),
            app_url: Mutex::new(None),
        })
        .setup(|app| {
            install_tray(app.handle())?;

            let started_hidden = std::env::args().any(|arg| arg == AUTOSTART_HIDDEN_ARG);
            if let Some(window) = app.get_webview_window("main") {
                if !started_hidden {
                    let _ = window.show();
                }
                #[cfg(debug_assertions)]
                window.open_devtools();
            }

            // Sidecar startup can take tens of seconds; keep the event loop free so the splash renders.
            let handle = app.handle().clone();
            std::thread::spawn(move || start_backend(&handle));
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .build(tauri::generate_context!())
        .expect("failed to build tauri")
        .run(|app_handle, event| {
            if let tauri::RunEvent::ExitRequested { .. } = event {
                if let Some(state) = app_handle.try_state::<AppState>() {
                    if let Ok(mut guard) = state.backend.lock() {
                        if let Some(handle) = guard.take() {
                            handle.shutdown();
                        }
                    }
                }
            }
        });
}
