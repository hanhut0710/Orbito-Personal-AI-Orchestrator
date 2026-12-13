//! Local FastAPI backend lifecycle manager implementing ADR-0003.
//!
//! Responsibilities:
//! - Dev Mode: connects to an externally running FastAPI server on `127.0.0.1:8765` if reachable
//!   (or when `ORBITO_EXTERNAL_BACKEND=1`), preserving `uvicorn --reload`.
//! - Managed Mode: binds an ephemeral loopback port, generates a 256-bit session token,
//!   spawns the local Python FastAPI process with `ORBITO_PORT`, `ORBITO_AUTH_TOKEN`,
//!   `ORBITO_DATA_DIR`, and `ORBITO_PARENT_PID`, and polls `/api/v1/health`.
//! - Windows-safe Shutdown: calls authenticated `POST /internal/shutdown`, waits briefly for
//!   SQLite WAL checkpointing, and falls back to terminating the child process if needed.

use std::env;
use std::io::{self, Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use serde::Serialize;

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

const DEFAULT_DEV_PORT: u16 = 8765;

/// Payload returned to React via the `get_backend_config` Tauri IPC command.
#[derive(Clone, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct BackendConfigPayload {
    pub base_url: String,
    pub token: Option<String>,
}

/// Manages the optional child FastAPI process and exposes connection config to the frontend.
pub struct BackendManager {
    config: BackendConfigPayload,
    port: u16,
    child: Mutex<Option<Child>>,
}

impl BackendManager {
    /// Initialize either an external Dev Mode connection or a managed local FastAPI child process.
    pub fn start(app_data_dir: PathBuf) -> Result<Self, String> {
        let force_external = env::var("ORBITO_EXTERNAL_BACKEND")
            .map(|v| v == "1" || v.eq_ignore_ascii_case("true"))
            .unwrap_or(false);

        if force_external || (cfg!(debug_assertions) && http_get_health(DEFAULT_DEV_PORT)) {
            let token = env::var("ORBITO_AUTH_TOKEN")
                .ok()
                .filter(|v| !v.trim().is_empty());
            return Ok(Self {
                config: BackendConfigPayload {
                    base_url: format!("http://127.0.0.1:{DEFAULT_DEV_PORT}"),
                    token,
                },
                port: DEFAULT_DEV_PORT,
                child: Mutex::new(None),
            });
        }

        let port = pick_ephemeral_port()
            .map_err(|e| format!("Failed to allocate ephemeral loopback port: {e}"))?;
        let token = generate_session_token()
            .map_err(|e| format!("Failed to generate 256-bit session token: {e}"))?;

        std::fs::create_dir_all(&app_data_dir)
            .map_err(|e| format!("Failed to create ORBITO_DATA_DIR: {e}"))?;

        let (backend_dir, python_bin) = resolve_backend_runtime()?;

        // Ensure SQLite schema is up-to-date before accepting API traffic.
        let mut migrate_cmd = Command::new(&python_bin);
        migrate_cmd
            .current_dir(&backend_dir)
            .args(["-m", "alembic", "upgrade", "head"])
            .env("ORBITO_DATA_DIR", &app_data_dir)
            .stdout(Stdio::null())
            .stderr(Stdio::piped());
        #[cfg(windows)]
        migrate_cmd.creation_flags(CREATE_NO_WINDOW);

        let migrate_out = migrate_cmd
            .output()
            .map_err(|e| format!("Failed to execute Alembic migration: {e}"))?;
        if !migrate_out.status.success() {
            let stderr = String::from_utf8_lossy(&migrate_out.stderr);
            return Err(format!("Alembic migration failed: {stderr}"));
        }

        let parent_pid = std::process::id().to_string();
        let mut cmd = Command::new(&python_bin);
        cmd.current_dir(&backend_dir)
            .args([
                "-m",
                "uvicorn",
                "orbito.main:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                &port.to_string(),
            ])
            .env("ORBITO_HOST", "127.0.0.1")
            .env("ORBITO_PORT", port.to_string())
            .env("ORBITO_AUTH_TOKEN", &token)
            .env("ORBITO_DATA_DIR", &app_data_dir)
            .env("ORBITO_PARENT_PID", &parent_pid)
            .stdout(Stdio::null())
            .stderr(Stdio::inherit());
        #[cfg(windows)]
        cmd.creation_flags(CREATE_NO_WINDOW);

        let mut child = cmd
            .spawn()
            .map_err(|e| format!("Failed to spawn local FastAPI backend: {e}"))?;

        let ready = wait_for_health(port, &mut child, Duration::from_secs(15));
        if !ready {
            let _ = child.kill();
            let _ = child.wait();
            return Err(format!(
                "Local FastAPI backend did not become healthy on 127.0.0.1:{port} within 15s."
            ));
        }

        Ok(Self {
            config: BackendConfigPayload {
                base_url: format!("http://127.0.0.1:{port}"),
                token: Some(token),
            },
            port,
            child: Mutex::new(Some(child)),
        })
    }

    pub fn config(&self) -> BackendConfigPayload {
        self.config.clone()
    }

    /// Gracefully stop the managed FastAPI child process via POST /internal/shutdown (ADR-0003).
    pub fn shutdown(&self) {
        let Ok(mut guard) = self.child.lock() else {
            return;
        };
        let Some(mut child) = guard.take() else {
            return;
        };

        let _ = http_post_shutdown(self.port, self.config.token.as_deref());

        let deadline = Instant::now() + Duration::from_secs(2);
        while Instant::now() < deadline {
            if let Ok(Some(_)) = child.try_wait() {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }

        let _ = child.kill();
        let _ = child.wait();
    }
}

/// Generate a 256-bit (64 hex char) cryptographically secure session token.
pub fn generate_session_token() -> Result<String, getrandom::Error> {
    let mut bytes = [0u8; 32];
    getrandom::getrandom(&mut bytes)?;
    let mut hex = String::with_capacity(64);
    for b in bytes {
        use std::fmt::Write as _;
        let _ = write!(&mut hex, "{b:02x}");
    }
    Ok(hex)
}

/// Allocate an available ephemeral port bound strictly to 127.0.0.1.
pub fn pick_ephemeral_port() -> io::Result<u16> {
    let listener = TcpListener::bind("127.0.0.1:0")?;
    Ok(listener.local_addr()?.port())
}

/// Minimal loopback HTTP/1.1 GET probe for `/api/v1/health`.
pub fn http_get_health(port: u16) -> bool {
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(300)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(500)));
    let req = format!(
        "GET /api/v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = [0u8; 256];
    let Ok(n) = stream.read(&mut buf) else {
        return false;
    };
    let head = String::from_utf8_lossy(&buf[..n]);
    head.starts_with("HTTP/1.1 200") || head.starts_with("HTTP/1.0 200")
}

/// Minimal loopback HTTP/1.1 POST request for `/internal/shutdown` with Bearer token.
pub fn http_post_shutdown(port: u16, token: Option<&str>) -> bool {
    let addr: SocketAddr = ([127, 0, 0, 1], port).into();
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, Duration::from_millis(500)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(500)));
    let auth_line = match token {
        Some(t) => format!("Authorization: Bearer {t}\r\n"),
        None => String::new(),
    };
    let req = format!(
        "POST /internal/shutdown HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{auth_line}Content-Length: 0\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = [0u8; 256];
    let Ok(n) = stream.read(&mut buf) else {
        return false;
    };
    let head = String::from_utf8_lossy(&buf[..n]);
    head.starts_with("HTTP/1.1 200") || head.starts_with("HTTP/1.0 200")
}

fn wait_for_health(port: u16, child: &mut Child, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if let Ok(Some(_)) = child.try_wait() {
            return false;
        }
        if http_get_health(port) {
            return true;
        }
        thread::sleep(Duration::from_millis(150));
    }
    false
}

/// Locate `apps/backend` and its Python virtual environment for Phase 3-4 development runs.
fn resolve_backend_runtime() -> Result<(PathBuf, PathBuf), String> {
    if let (Ok(dir), Ok(py)) = (env::var("ORBITO_BACKEND_DIR"), env::var("ORBITO_BACKEND_PYTHON")) {
        return Ok((PathBuf::from(dir), PathBuf::from(py)));
    }

    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(cwd) = env::current_dir() {
        for ancestor in cwd.ancestors() {
            candidates.push(ancestor.join("apps").join("backend"));
        }
    }
    // Compile-time fallback pointing from `apps/desktop/src-tauri` to `apps/backend`.
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    if let Some(repo_root) = manifest_dir.parent().and_then(Path::parent).and_then(Path::parent) {
        candidates.push(repo_root.join("apps").join("backend"));
    }

    for backend_dir in candidates {
        if !backend_dir.is_dir() {
            continue;
        }
        let venv_python = if cfg!(windows) {
            backend_dir.join(".venv").join("Scripts").join("python.exe")
        } else {
            backend_dir.join(".venv").join("bin").join("python")
        };
        if venv_python.is_file() {
            return Ok((backend_dir, venv_python));
        }
    }

    Err(
        "Could not locate apps/backend/.venv Python interpreter. Run `uv sync --directory apps/backend` or set ORBITO_BACKEND_DIR & ORBITO_BACKEND_PYTHON."
            .to_string(),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn session_token_is_256bit_hex_and_unique() {
        let t1 = generate_session_token().expect("token 1");
        let t2 = generate_session_token().expect("token 2");
        assert_eq!(t1.len(), 64);
        assert!(t1.chars().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(t1, t2);
    }

    #[test]
    fn pick_ephemeral_port_returns_nonzero_port() {
        let port = pick_ephemeral_port().expect("ephemeral port");
        assert!(port > 0);
    }

    #[test]
    fn http_health_and_shutdown_probes_work_against_loopback_listener() {
        let listener = TcpListener::bind("127.0.0.1:0").expect("bind test listener");
        let port = listener.local_addr().unwrap().port();

        let server = thread::spawn(move || {
            // 1. Handle health probe
            let (mut s1, _) = listener.accept().unwrap();
            let mut req1 = [0u8; 512];
            let n1 = s1.read(&mut req1).unwrap();
            let req1_str = String::from_utf8_lossy(&req1[..n1]);
            assert!(req1_str.starts_with("GET /api/v1/health HTTP/1.1"));
            s1.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
                .unwrap();

            // 2. Handle authenticated shutdown probe
            let (mut s2, _) = listener.accept().unwrap();
            let mut req2 = [0u8; 512];
            let n2 = s2.read(&mut req2).unwrap();
            let req2_str = String::from_utf8_lossy(&req2[..n2]);
            assert!(req2_str.starts_with("POST /internal/shutdown HTTP/1.1"));
            assert!(req2_str.contains("Authorization: Bearer test-token-xyz"));
            s2.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
                .unwrap();
        });

        assert!(http_get_health(port));
        assert!(http_post_shutdown(port, Some("test-token-xyz")));
        server.join().unwrap();
    }
}
