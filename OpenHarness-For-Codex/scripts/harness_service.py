#!/usr/bin/env python3
"""Local service manager for OpenHarness workspaces.

The harness uses this script as its "hands" for runtime operations:

- detect what kind of project sits in `project_src/`
- install dependencies
- start and stop the local service
- perform a simple HTTP probe

The script keeps a small state file so later steps can discover the active URL,
port, PID, and log file without guessing.
"""

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

STATE_FILE = ".harness_service.json"


def detect_project(src_dir: Path) -> dict:
    """Infer project type, install command, start command, and default port."""
    # 1. Node.js / React / Vite projects expose their runtime intent through
    # `package.json` scripts, so we inspect that file first.
    if (src_dir / "package.json").exists():
        pkg = json.loads((src_dir / "package.json").read_text(encoding="utf-8"))
        scripts = pkg.get("scripts", {})
        if "dev" in scripts:
            return {"type": "node_vite", "install_cmd": "npm install", "start_cmd": "npm run dev", "default_port": 5173}
        if "start" in scripts:
            return {"type": "node_cra", "install_cmd": "npm install", "start_cmd": "npm start", "default_port": 3000}
        return {"type": "node_serve", "install_cmd": "npm install", "start_cmd": "npx serve . -p {port}", "default_port": 3000}

    # 2. Python services are detected by a small heuristic over common entrypoint
    # filenames and imported framework names.
    for fname in ["main.py", "app.py", "server.py"]:
        fp = src_dir / fname
        if not fp.exists():
            continue
        content = fp.read_text(encoding="utf-8", errors="ignore")
        if "FastAPI" in content or "fastapi" in content:
            return {
                "type": "python_fastapi",
                "install_cmd": "pip install -r requirements.txt",
                "start_cmd": f"uvicorn {fname[:-3]}:app --host 0.0.0.0 --port {{port}} --reload",
                "default_port": 8000,
            }
        if "Flask" in content or "flask" in content:
            return {
                "type": "python_flask",
                "install_cmd": "pip install -r requirements.txt",
                "start_cmd": f"python3 {fname}",
                "default_port": 5000,
            }

    # 3. As a final fallback, serve a static site if HTML files are present.
    if list(src_dir.glob("*.html")):
        return {"type": "static_html", "install_cmd": None, "start_cmd": "python3 -m http.server {port}", "default_port": 8080}

    return {"type": "unknown", "install_cmd": None, "start_cmd": None, "default_port": 3000}


def find_free_port(start: int) -> int:
    """Find the first free TCP port in a small range near the preferred port."""
    for port in range(start, start + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"Cannot find free port ({start}~{start+30})")


def save_state(ws: Path, state: dict):
    """Persist the last known service runtime metadata."""
    (ws / STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")


def load_state(ws: Path) -> dict:
    """Load previously persisted runtime metadata if present."""
    p = ws / STATE_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def cmd_install(ws: Path, args):
    """Install project dependencies based on the detected project type."""
    src_dir = ws / "project_src"
    info = detect_project(src_dir)
    logs_dir = ws / "logs"
    logs_dir.mkdir(exist_ok=True)
    log_file = logs_dir / "install.log"

    print(f"[SERVICE] Project type: {info['type']}")

    if not info["install_cmd"]:
        print("[SERVICE] ℹ️ No dependency installation needed (static project or unrecognized type)")
        return

    print(f"[SERVICE] Install command: {info['install_cmd']}")
    print(f"[SERVICE] Log: {log_file}")

    with open(log_file, "w", encoding="utf-8") as lf:
        result = subprocess.run(info["install_cmd"], shell=True, cwd=str(src_dir), stdout=lf, stderr=lf)

    if result.returncode == 0:
        print("[SERVICE] ✅ Dependencies installed successfully")
    else:
        print(f"[SERVICE] ❌ Dependency installation failed (exit code {result.returncode})")
        print(f"[SERVICE] Agent please read {log_file} for error details, construct repair prompt for Codex")
        sys.exit(1)


def cmd_start(ws: Path, args):
    """Start the detected service, persist runtime state, and probe readiness."""
    src_dir = ws / "project_src"
    if not src_dir.exists():
        print(f"[SERVICE] ❌ project_src directory does not exist: {src_dir}")
        sys.exit(1)

    info = detect_project(src_dir)
    print(f"[SERVICE] Project type: {info['type']}")

    if not info["start_cmd"]:
        print("[SERVICE] ❌ Unable to recognize start command, please specify startup method in mission.md")
        sys.exit(1)

    requested_port = args.port or info["default_port"]
    port = find_free_port(requested_port)
    if port != requested_port:
        print(f"[SERVICE] ⚠️ Port {requested_port} is occupied, automatically switched to {port}")

    cmd = info["start_cmd"].replace("{port}", str(port))
    logs_dir = ws / "logs"
    logs_dir.mkdir(exist_ok=True)
    log_file = logs_dir / "service.log"

    print(f"[SERVICE] Start command: {cmd}")
    print(f"[SERVICE] Log file: {log_file}")

    with open(log_file, "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(
            cmd,
            shell=True,
            cwd=str(src_dir),
            stdout=lf,
            stderr=lf,
            preexec_fn=os.setsid,
        )

    state = {
        "pid": proc.pid,
        "pgid": os.getpgid(proc.pid),
        "port": port,
        "url": f"http://localhost:{port}",
        "type": info["type"],
        "log": str(log_file),
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    save_state(ws, state)

    # Poll the service instead of assuming startup succeeded. This gives the
    # harness an objective answer it can feed into later evaluation steps.
    url = state["url"]
    print(f"[SERVICE] Waiting for service readiness: {url}")
    for i in range(30):
        time.sleep(1)
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                if resp.status < 500:
                    print(f"[SERVICE] ✅ Service is ready: {url}")
                    print(f"[SERVICE] PID={proc.pid} | Port={port}")
                    print(f"\n[SERVICE] Agent next step: run harness_eval.py for external validation")
                    return
        except Exception:
            pass
        if i % 5 == 4:
            print(f"[SERVICE] Waiting... ({i+1}/30 seconds)")

    print(f"\n[SERVICE] ⚠️ Service startup timeout (30 seconds), possible errors")
    print(f"[SERVICE] Agent please read the following logs to diagnose:")
    try:
        tail = log_file.read_text(encoding="utf-8", errors="ignore")[-2000:]
        print("─" * 50)
        print(tail)
        print("─" * 50)
    except Exception:
        pass
    print(f"[SERVICE] Suggestion: include the above error information in Codex prompt for repair")


def cmd_stop(ws: Path, args):
    """Stop the previously recorded service process or process group."""
    state = load_state(ws)
    if not state:
        print("[SERVICE] No running service record found")
        return
    pgid, pid = state.get("pgid"), state.get("pid")
    try:
        if pgid:
            os.killpg(pgid, signal.SIGTERM)
            print(f"[SERVICE] ✅ Process group PGID={pgid} stopped")
        elif pid:
            os.kill(pid, signal.SIGTERM)
            print(f"[SERVICE] ✅ Process PID={pid} stopped")
    except ProcessLookupError:
        print("[SERVICE] Process does not exist (may have exited on its own)")
    state_path = ws / STATE_FILE
    if state_path.exists():
        state_path.unlink()


def cmd_status(ws: Path, args):
    """Print the recorded runtime status and perform a quick health probe."""
    state = load_state(ws)
    if not state:
        print("[SERVICE] No service record found")
        return
    pid = state.get("pid")
    url = state.get("url", "")
    print(f"[SERVICE] Type: {state.get('type')} | PID: {pid} | Port: {state.get('port')}")
    print(f"[SERVICE] URL: {url}")
    print(f"[SERVICE] Start time: {state.get('started_at')}")
    try:
        os.kill(pid, 0)
        print("[SERVICE] Process status: ✅ Running")
    except ProcessLookupError:
        print("[SERVICE] Process status: ❌ Exited")
    if url:
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                print(f"[SERVICE] HTTP health check: ✅ {resp.status}")
        except Exception as e:
            print(f"[SERVICE] HTTP health check: ❌ {e}")


def cmd_probe(ws: Path, args):
    """Probe a service URL directly, optionally using recorded workspace state."""
    state = load_state(ws)
    url = args.url or (state.get("url") if state else None)
    if not url:
        print("[SERVICE] ❌ No URL specified and no service record found")
        sys.exit(1)
    retries = getattr(args, "retries", 10)
    for i in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                print(f"[SERVICE] ✅ HTTP {resp.status} — Service is healthy: {url}")
                sys.exit(0)
        except Exception as e:
            print(f"[SERVICE] Attempt {i+1}/{retries} failed: {e}")
            time.sleep(3)
    print("[SERVICE] ❌ Health check failed, service unreachable")
    sys.exit(1)


def main():
    """CLI entrypoint for install/start/stop/status/probe subcommands."""
    p = argparse.ArgumentParser(description="OpenHarness For Codex Local Service Manager")
    p.add_argument("workspace")
    sub = p.add_subparsers(dest="command")
    sub.add_parser("install")
    ps = sub.add_parser("start")
    ps.add_argument("--port", type=int, default=0)
    sub.add_parser("stop")
    sub.add_parser("status")
    pp = sub.add_parser("probe")
    pp.add_argument("--url", default="")
    pp.add_argument("--retries", type=int, default=10)
    args = p.parse_args()
    ws = Path(args.workspace).resolve()
    dispatch = {"install": cmd_install, "start": cmd_start, "stop": cmd_stop, "status": cmd_status, "probe": cmd_probe}
    if args.command in dispatch:
        dispatch[args.command](ws, args)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
