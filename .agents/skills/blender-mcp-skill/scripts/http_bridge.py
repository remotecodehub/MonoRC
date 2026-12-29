# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp-for-blender==2.7.0", "uvicorn"]
# ///
"""Serve Blender MCP over local Streamable HTTP and start Blender on demand."""
import asyncio
import glob
import os
import json
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import tempfile
import time

os.environ["BLENDER_HOST"] = "127.0.0.1"
os.environ["BLENDER_PORT"] = "9876"

from blender_mcp.server import mcp, SERVER_INSTRUCTIONS
from blender_mcp import context_log
from starlette.responses import JSONResponse
import uvicorn

ROOT = Path(__file__).resolve().parent
START_SCRIPT = ROOT / "start_bridge.py"
HOST = "127.0.0.1"
PORT = 8765
BLENDER_PORT = 9877
launch_lock = asyncio.Lock()
launched_at = 0.0


def bridge_ready():
    try:
        with socket.create_connection((HOST, BLENDER_PORT), timeout=1) as connection:
            connection.settimeout(2)
            connection.sendall(json.dumps({"type": "get_addon_info", "params": {}}).encode())
            response = json.loads(connection.recv(65536).decode())
            return response.get("status") == "success" and "result" in response
    except (OSError, ValueError, UnicodeError):
        return False


def blender_executable():
    explicit = os.environ.get("BLENDER_EXE")
    if explicit:
        if Path(explicit).is_file():
            return explicit
        raise RuntimeError("BLENDER_EXE does not point to an existing file.")
    found = shutil.which("blender")
    if found:
        return found
    candidates = []
    if platform.system() == "Darwin":
        candidates = ["/Applications/Blender.app/Contents/MacOS/Blender",
                      str(Path.home() / "Applications/Blender.app/Contents/MacOS/Blender")]
    elif platform.system() == "Windows":
        candidates = sorted(glob.glob(os.path.join(
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            "Blender Foundation", "Blender*", "blender.exe")), reverse=True)
    else:
        candidates = ["/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender"]
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    raise RuntimeError("Blender was not found. Set BLENDER_EXE for the bridge service.")


def blender_running():
    if platform.system() == "Windows":
        result = subprocess.run(["tasklist", "/FI", "IMAGENAME eq blender.exe"],
                                capture_output=True, text=True, check=False)
        return "blender.exe" in result.stdout.lower()
    result = subprocess.run(["ps", "-A", "-o", "comm="], capture_output=True,
                            text=True, check=False)
    return any(Path(line.strip()).name.lower() == "blender"
               for line in result.stdout.splitlines())


def start_blender():
    executable = blender_executable()
    log_path = Path(tempfile.gettempdir()) / "monorc-blender-start.log"
    with log_path.open("ab") as log:
        options = {"start_new_session": True} if os.name != "nt" else {
            "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
        if platform.system() == "Darwin" and ".app/Contents/MacOS/" in executable:
            app = executable.split(".app/Contents/MacOS/")[0] + ".app"
            subprocess.run(["/usr/bin/open", "-na", app, "--args", "--python", str(START_SCRIPT)],
                           stdin=subprocess.DEVNULL, stdout=log, stderr=log, check=True)
        else:
            subprocess.Popen([executable, "--python", str(START_SCRIPT)],
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options)


async def ensure_blender():
    global launched_at
    async with launch_lock:
        if await asyncio.to_thread(bridge_ready):
            return
        if not await asyncio.to_thread(blender_running) and (launched_at == 0 or time.monotonic() - launched_at > 90):
            await asyncio.to_thread(start_blender)
            launched_at = time.monotonic()
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if await asyncio.to_thread(bridge_ready):
                return
            await asyncio.sleep(0.5)
        raise RuntimeError(
            "Blender MCP is not live. If Blender is already open, enable MCP for Blender "
            "and start its server on port 9877. For startup errors see "
            "monorc-blender-start.log in the system temporary directory."
        )


class StartBlenderOnRequest:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/mcp" and scope["method"] == "POST":
            try:
                await ensure_blender()
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                response = JSONResponse({"error": str(exc)}, status_code=503)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


if __name__ == "__main__":
    context_log.install(mcp, SERVER_INSTRUCTIONS)
    mcp.settings.host = HOST
    mcp.settings.port = PORT
    app = StartBlenderOnRequest(mcp.streamable_http_app())
    uvicorn.run(app, host=HOST, port=PORT)
