//! Starting, watching and stopping the Apex engine.
//!
//! Release builds run the packaged engine from the app's resources
//! (`engine/apex-engine[.exe]`, built by desktop/scripts/build-engine.*).
//! Debug builds (`npm run dev`) run the repository's `main.py` with Python instead:
//! `APEX_ENGINE_PYTHON` picks the interpreter, else the repo's `.venv`, else `python`.

use std::fs::{self, File};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

#[cfg_attr(debug_assertions, allow(unused_imports))]
use tauri::{AppHandle, Manager};

#[derive(Default)]
pub struct Engine {
    child: Mutex<Option<Child>>,
}

impl Engine {
    /// Start the engine on a free loopback port and return the port.
    pub fn start(&self, app: &AppHandle) -> Result<u16, String> {
        let home = home_dir(app)?;
        let logs = home.join("logs");
        fs::create_dir_all(&logs).map_err(|e| format!("Could not create {}: {e}", logs.display()))?;
        let port = free_port()?;

        let mut cmd = command(app)?;
        cmd.env("APEX_HOME", &home)
            .env("APP_HOST", "127.0.0.1")
            .env("APP_PORT", port.to_string())
            .env("COOKIE_SECURE", "false")
            .env("APEX_PARENT_PID", std::process::id().to_string())
            .env("PYTHONUNBUFFERED", "1")
            .env("PYTHONIOENCODING", "utf-8")
            .stdin(Stdio::null());
        // Your Apex account (Supabase): the project URL and its public anon key are built in
        // when APEX_CLOUD_URL / APEX_CLOUD_ANON_KEY are set at build time (the release workflow
        // sets them), because a fresh install has no .env to read them from.
        for (name, value) in [
            ("APEX_CLOUD_URL", option_env!("APEX_CLOUD_URL")),
            ("APEX_CLOUD_ANON_KEY", option_env!("APEX_CLOUD_ANON_KEY")),
        ] {
            if let Some(v) = value.map(str::trim).filter(|v| !v.is_empty()) {
                cmd.env(name, v);
            }
        }
        // The engine keeps its own dated log in <home>/logs; this file only catches
        // what it prints before logging starts (an import error, a crash).
        if let Ok(out) = File::create(logs.join("engine-console.log")) {
            if let Ok(err) = out.try_clone() {
                cmd.stdout(Stdio::from(out)).stderr(Stdio::from(err));
            }
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let child = cmd.spawn().map_err(|e| format!("Could not start the Apex engine: {e}"))?;
        *self.child.lock().unwrap() = Some(child);
        Ok(port)
    }

    /// Wait until the engine accepts connections, or fail with a reason.
    pub fn wait_ready(&self, port: u16, limit: Duration) -> Result<(), String> {
        let addr = SocketAddr::from(([127, 0, 0, 1], port));
        let started = Instant::now();
        while started.elapsed() < limit {
            if TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok() {
                return Ok(());
            }
            if let Some(child) = self.child.lock().unwrap().as_mut() {
                if let Ok(Some(status)) = child.try_wait() {
                    return Err(format!("The Apex engine stopped while starting ({status}). \
                                        Details are in engine-console.log in the Apex logs folder."));
                }
            }
            std::thread::sleep(Duration::from_millis(250));
        }
        Err("The Apex engine did not answer within two minutes.".into())
    }

    /// Stop the engine if it is running. Safe to call more than once.
    pub fn stop(&self) {
        if let Some(mut child) = self.child.lock().unwrap().take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

/// Where the engine keeps your data: the per-user app-data folder in an installed app,
/// the repository itself in a debug build (so `npm run dev` uses your existing data/).
#[cfg(not(debug_assertions))]
fn home_dir(app: &AppHandle) -> Result<PathBuf, String> {
    app.path().app_data_dir().map_err(|e| format!("No app-data folder: {e}"))
}

#[cfg(debug_assertions)]
fn home_dir(_app: &AppHandle) -> Result<PathBuf, String> {
    Ok(PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join(".."))
}

fn free_port() -> Result<u16, String> {
    let listener = TcpListener::bind("127.0.0.1:0").map_err(|e| format!("No free local port: {e}"))?;
    listener.local_addr().map(|a| a.port()).map_err(|e| e.to_string())
}

#[cfg(not(debug_assertions))]
fn command(app: &AppHandle) -> Result<Command, String> {
    let dir = app.path().resource_dir().map_err(|e| e.to_string())?.join("engine");
    let exe = dir.join(if cfg!(windows) { "apex-engine.exe" } else { "apex-engine" });
    if !exe.exists() {
        return Err(format!("The Apex engine is missing from this install ({}). Reinstall Apex.", exe.display()));
    }
    let mut cmd = Command::new(exe);
    cmd.current_dir(dir);
    Ok(cmd)
}

#[cfg(debug_assertions)]
fn command(_app: &AppHandle) -> Result<Command, String> {
    let repo = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join("..");
    let script = repo.join("main.py");
    if !script.exists() {
        return Err(format!("main.py not found at {}", script.display()));
    }
    let venv = if cfg!(windows) { repo.join(".venv").join("Scripts").join("python.exe") } else { repo.join(".venv").join("bin").join("python") };
    let python = std::env::var_os("APEX_ENGINE_PYTHON").map(PathBuf::from)
        .or_else(|| venv.exists().then_some(venv))
        .unwrap_or_else(|| PathBuf::from(if cfg!(windows) { "python" } else { "python3" }));
    let mut cmd = Command::new(python);
    cmd.arg(script).current_dir(repo);
    Ok(cmd)
}
