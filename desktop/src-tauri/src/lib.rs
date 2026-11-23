pub mod claude_cli;
pub mod deep_link;
pub mod keychain;
pub mod nav;
pub mod shell_log;
pub mod sidecar;
pub mod tray;
pub mod tray_poll;

use std::sync::Mutex;

use deep_link::open_deep_link;
use nav::log_path_hint;
use shell_log::ShellLogBuffer;
use sidecar::{resolve_backend_url, BackendHandle};
use tauri::{AppHandle, Manager, Url};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_deep_link::DeepLinkExt;
use tauri_plugin_opener::OpenerExt;
use tray::install_tray;
use tray_poll::start_tray_poll;

const AUTOSTART_HIDDEN_ARG: &str = "--hidden";

pub struct AppState {
    pub backend: Mutex<Option<BackendHandle>>,
    pub app_url: Mutex<Option<String>>,
    pub shell_log: ShellLogBuffer,
}

/// Runs on a worker thread: starting the backend blocks for seconds.
/// `navigate`/`eval` are safe here; Tauri dispatches them to the UI thread.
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
                if let Err(err) = window.navigate(parsed) {
                    eprintln!("navigate to {url} failed: {err}");
                }
            }
            start_tray_poll(app.clone());
        }
        Err(err) => {
            let tail = app
                .try_state::<AppState>()
                .map(|state| state.shell_log.tail(24))
                .unwrap_or_default();
            let mut message = format!(
                "Failed to start APIRipple.\n{err}\n\nLogs:\n{}",
                log_path_hint()
            );
            if !tail.is_empty() {
                message.push_str("\n\nRecent backend output:\n");
                message.push_str(&tail.join("\n"));
            }
            eprintln!("{message}");
            if let Some(window) = window {
                let _ = window.eval(format!(
                    "document.body.innerHTML = '<pre style=\"white-space:pre-wrap;padding:2rem\">' + {} + '</pre>';",
                    serde_json::to_string(&message).unwrap_or_default()
                ));
                let _ = window.show();
            }
        }
    }
}

fn handle_startup_urls(app: &AppHandle, args: &[String]) {
    for arg in args {
        if open_deep_link(app, arg) {
            return;
        }
    }
}

/// `async` so Tauri runs it off the UI thread; it makes blocking HTTP calls.
#[tauri::command]
async fn open_in_obsidian(app: AppHandle, note_path: Option<String>) -> Result<(), String> {
    tray::open_vault_in_obsidian(&app, note_path.as_deref());
    Ok(())
}

#[tauri::command]
fn pick_vault_directory(app: AppHandle) -> Result<Option<String>, String> {
    let picked = app
        .dialog()
        .file()
        .set_title("Choose Obsidian vault folder")
        .blocking_pick_folder();
    Ok(picked.map(|p| p.to_string()))
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| {
            handle_startup_urls(app, &args);
            tray::show_main_window(app);
        }))
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_deep_link::init())
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacosLauncher::LaunchAgent,
            Some(vec![AUTOSTART_HIDDEN_ARG]),
        ))
        .plugin(
            tauri::plugin::Builder::<tauri::Wry, ()>::new("nav-guard")
                .on_navigation(|webview, url| {
                    if nav::is_allowed_in_webview(url.as_str()) {
                        return true;
                    }
                    // This callback runs inside WebView2's NavigationStarting handler on the
                    // UI thread. Opening the system browser synchronously here hangs the app.
                    let app = webview.app_handle().clone();
                    let external = url.to_string();
                    std::thread::spawn(move || {
                        let _ = app.opener().open_url(external, None::<&str>);
                    });
                    false
                })
                .build(),
        )
        .manage(AppState {
            backend: Mutex::new(None),
            app_url: Mutex::new(None),
            shell_log: ShellLogBuffer::default(),
        })
        .invoke_handler(tauri::generate_handler![
            open_in_obsidian,
            pick_vault_directory,
            claude_cli::detect_claude_cli
        ])
        .setup(|app| {
            install_tray(app.handle())?;

            #[cfg(desktop)]
            {
                let handle = app.handle().clone();
                app.deep_link().on_open_url(move |event| {
                    for url in event.urls() {
                        let _ = open_deep_link(&handle, url.as_ref());
                    }
                });
                let _ = app.deep_link().register("apiripple");
            }

            let started_hidden = std::env::args().any(|arg| arg == AUTOSTART_HIDDEN_ARG);
            if let Some(window) = app.get_webview_window("main") {
                if !started_hidden {
                    let _ = window.show();
                }
                #[cfg(feature = "devtools")]
                if std::env::var("APIRIPPLE_DEVTOOLS").is_ok_and(|v| v == "1") {
                    window.open_devtools();
                }
            }

            let handle = app.handle().clone();
            let args: Vec<String> = std::env::args().collect();
            std::thread::spawn(move || {
                start_backend(&handle);
                handle_startup_urls(&handle, &args);
            });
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
