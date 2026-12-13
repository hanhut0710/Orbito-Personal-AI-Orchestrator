mod backend;

use backend::{BackendConfigPayload, BackendManager};
use tauri::{Manager, RunEvent};

#[tauri::command]
fn get_backend_config(state: tauri::State<'_, BackendManager>) -> BackendConfigPayload {
    state.config()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let app_data_dir = app
                .path()
                .app_data_dir()
                .map_err(|e| format!("Failed to resolve OS app_data_dir: {e}"))?;
            let manager = BackendManager::start(app_data_dir)?;
            app.manage(manager);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![get_backend_config])
        .build(tauri::generate_context!())
        .expect("Failed to build Orbito Tauri application");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(manager) = app_handle.try_state::<BackendManager>() {
                manager.shutdown();
            }
        }
    });
}
