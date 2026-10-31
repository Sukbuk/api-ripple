pub mod sidecar;

use std::sync::Mutex;

use sidecar::{BackendHandle, resolve_backend_url};

pub struct AppState {
    pub backend: Mutex<Option<BackendHandle>>,
    pub app_url: Mutex<Option<String>>,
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
            Some(vec![]),
        ))
        .manage(AppState {
            backend: Mutex::new(None),
            app_url: Mutex::new(None),
        })
        .setup(|app| {
            let url = resolve_backend_url(app.handle())?;
            {
                let state = app.state::<AppState>();
                *state.app_url.lock().expect("app_url lock") = Some(url.clone());
            }
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.eval(&format!("window.location.replace({url:?});"));
            }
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
