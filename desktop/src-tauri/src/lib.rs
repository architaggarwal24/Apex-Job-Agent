//! The Apex desktop app.
//!
//! A thin native shell around the Apex engine (the Python app, packaged as a sidecar
//! until it is ported to Rust):
//!
//! 1. shows a local splash screen,
//! 2. starts the engine on a free loopback port with its data in the per-user
//!    app-data folder (APEX_HOME) and a token made for this launch
//!    (APEX_DESKTOP_TOKEN): the engine answers nothing but this window,
//! 3. waits for the engine to answer, then lets the window in with that token
//!    and loads its UI,
//! 4. keeps running in the tray when the window is closed, so queued applications
//!    keep going, and stops the engine when you quit.
//!
//! Links to anything other than the engine (job postings, docs) open in your normal
//! browser. The engine's pages get no access to Tauri commands (see capabilities/).

mod engine;

use std::sync::atomic::{AtomicBool, AtomicU16, Ordering};
use std::sync::Arc;

use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder, WindowEvent};
use tauri_plugin_opener::OpenerExt;

use engine::Engine;

const MAIN: &str = "main";

/// Shared state: the running engine, and whether the app is quitting (so closing
/// the window is allowed to end it instead of hiding to the tray).
pub struct Shell {
    engine: Engine,
    quitting: AtomicBool,
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| show_main(app)))
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(|app| {
            let port = Arc::new(AtomicU16::new(0));
            app.manage(Shell { engine: Engine::default(), quitting: AtomicBool::new(false) });

            build_window(app.handle(), port.clone())?;
            build_tray(app.handle())?;

            let handle = app.handle().clone();
            std::thread::spawn(move || start_engine(handle, port));

            #[cfg(not(debug_assertions))]
            {
                let handle = app.handle().clone();
                tauri::async_runtime::spawn(async move { check_for_update(handle).await });
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("could not build the Apex desktop app")
        .run(|app, event| match event {
            RunEvent::WindowEvent { label, event: WindowEvent::CloseRequested { api, .. }, .. } if label == MAIN => {
                // Closing the window keeps Apex running in the tray: the queue keeps working.
                if !app.state::<Shell>().quitting.load(Ordering::SeqCst) {
                    api.prevent_close();
                    if let Some(w) = app.get_webview_window(MAIN) {
                        let _ = w.hide();
                    }
                }
            }
            RunEvent::Exit => app.state::<Shell>().engine.stop(),
            _ => {}
        });
}

/// The main window: the splash first, then the engine's UI. Every navigation away
/// from the engine (or the splash) opens in the system browser instead.
fn build_window(app: &AppHandle, port: Arc<AtomicU16>) -> tauri::Result<()> {
    let opener = app.clone();
    WebviewWindowBuilder::new(app, MAIN, WebviewUrl::App("index.html".into()))
        .title("Apex")
        .inner_size(1360.0, 880.0)
        .min_inner_size(1024.0, 680.0)
        .center()
        .on_navigation(move |url| {
            let p = port.load(Ordering::SeqCst);
            let local_engine = url.scheme() == "http" && url.host_str() == Some("127.0.0.1") && url.port() == Some(p) && p != 0;
            // The splash: tauri://localhost, or https://tauri.localhost on Windows. While
            // developing (`npm run dev`) the CLI serves it from its own server on this computer,
            // http://127.0.0.1:1430 - without this it opened in your browser instead.
            let splash = matches!(url.scheme(), "tauri" | "asset")
                || url.host_str() == Some("tauri.localhost")
                || (cfg!(debug_assertions) && url.scheme() == "http"
                    && matches!(url.host_str(), Some("localhost") | Some("127.0.0.1")));
            if local_engine || splash {
                return true;
            }
            if matches!(url.scheme(), "http" | "https" | "mailto") {
                let _ = opener.opener().open_url(url.as_str(), None::<&str>);
            }
            false
        })
        .build()?;
    Ok(())
}

fn build_tray(app: &AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "Open Apex", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit Apex", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&open, &quit])?;
    let mut tray = TrayIconBuilder::with_id("apex")
        .tooltip("Apex is running")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "open" => show_main(app),
            "quit" => quit_app(app),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                show_main(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?;
    Ok(())
}

fn show_main(app: &AppHandle) {
    if let Some(w) = app.get_webview_window(MAIN) {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
    }
}

fn quit_app(app: &AppHandle) {
    let shell = app.state::<Shell>();
    shell.quitting.store(true, Ordering::SeqCst);
    shell.engine.stop();
    app.exit(0);
}

/// Start the engine, wait until it answers, then point the window at it. Failures
/// are shown on the splash screen in plain words.
fn start_engine(app: AppHandle, port: Arc<AtomicU16>) {
    let shell = app.state::<Shell>();
    let result = shell.engine.start(&app).and_then(|p| {
        shell.engine.wait_ready(p, std::time::Duration::from_secs(120))?;
        Ok(p)
    });
    let Some(window) = app.get_webview_window(MAIN) else { return };
    match result {
        Ok(p) => {
            port.store(p, Ordering::SeqCst);
            if let Ok(url) = shell.engine.enter_url(p).parse() {
                let _ = window.navigate(url);
            }
        }
        Err(message) => {
            log::error!("engine did not start: {message}");
            let js = format!("window.apexFailed && window.apexFailed({})", js_string(&message));
            let _ = window.eval(&js);
        }
    }
}

fn js_string(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '<' => out.push_str("\\u003c"),
            c if (c as u32) < 0x20 => {}
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// Ask before installing an update; never install silently.
#[cfg(not(debug_assertions))]
async fn check_for_update(app: AppHandle) {
    use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};
    use tauri_plugin_updater::UpdaterExt;

    let Ok(updater) = app.updater() else { return };
    let Ok(Some(update)) = updater.check().await else { return };
    let question = format!("Apex {} is available (you have {}). Install it now? Apex restarts when it is done.",
                           update.version, update.current_version);
    let yes = app.dialog().message(question).title("Update Apex")
        .buttons(MessageDialogButtons::OkCancelCustom("Install and restart".into(), "Later".into()))
        .blocking_show();
    if yes && update.download_and_install(|_, _| {}, || {}).await.is_ok() {
        app.state::<Shell>().engine.stop();
        app.restart();
    }
}
