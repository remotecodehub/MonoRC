"""Activate and verify the project's Blender MCP HTTP endpoint."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL = "http://127.0.0.1:8765/mcp"
PROTOCOL = "2025-03-26"
ADDON_CHECK = (
    "import addon_utils; "
    "print('MONORC_MCP_ADDON=' + str(any("
    "m.__name__ == 'blender_mcp' for m in addon_utils.modules(refresh=True))))"
)


def find_project():
    for parent in Path(__file__).resolve().parents:
        if (parent / ".agents/skills/blender-mcp-skill/scripts/http_bridge.py").is_file():
            return parent
    raise RuntimeError("Project Blender MCP bridge was not found.")


def check_blender():
    executable = shutil.which("blender")
    if not executable:
        raise RuntimeError("Blender must be available as 'blender' on PATH.")
    executable = str(Path(executable).resolve())
    result = subprocess.run(
        [executable, "--background", "--python-exit-code", "1", "--python-expr", ADDON_CHECK],
        capture_output=True, text=True, timeout=60, check=False,
    )
    if result.returncode or "MONORC_MCP_ADDON=True" not in result.stdout:
        raise RuntimeError("MCP for Blender add-on was not found by the Blender on PATH. "
                           "Install the matching add-on before activating the bridge.")
    return str(Path(executable).resolve())


def listener_ready():
    try:
        with socket.create_connection(("127.0.0.1", 8765), timeout=1):
            return True
    except OSError:
        return False


def start_gateway(root, blender):
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv must be on PATH to start the project HTTP bridge.")
    env = os.environ.copy()
    env["BLENDER_EXE"] = blender
    log_path = Path(tempfile.gettempdir()) / "monorc-blender-http.log"
    options = {"start_new_session": True} if os.name != "nt" else {
        "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
    with log_path.open("ab") as log:
        process = subprocess.Popen(
            [uv, "run", "--script", str(Path(__file__).resolve().with_name("http_bridge.py"))],
            cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options,
        )
    return process, log_path


class Client:
    def __init__(self, timeout):
        self.timeout = timeout
        self.session = None
        self.sequence = 0

    def request(self, method, params=None, notification=False):
        self.sequence += 1
        payload = {"jsonrpc": "2.0", "method": method}
        if not notification:
            payload["id"] = self.sequence
        if params is not None:
            payload["params"] = params
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
            headers["MCP-Protocol-Version"] = PROTOCOL
        request = Request(URL, json.dumps(payload).encode(), headers, method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                self.session = response.headers.get("Mcp-Session-Id", self.session)
                body = response.read().decode()
                content_type = response.headers.get("Content-Type", "")
        except HTTPError as exc:
            raise RuntimeError(f"MCP HTTP {exc.code}: {exc.read().decode(errors='replace')}") from exc
        if notification:
            return None
        if "text/event-stream" in content_type:
            messages = [line[5:].strip() for line in body.splitlines() if line.startswith("data:")]
            records = [json.loads(message) for message in messages if message]
            data = next((item for item in records if item.get("id") == self.sequence), None)
            if data is None:
                raise RuntimeError("MCP event stream contained no matching response.")
        else:
            data = json.loads(body)
        if "error" in data:
            raise RuntimeError(f"MCP {method}: {data['error']}")
        return data["result"]

    def close(self):
        if self.session:
            request = Request(URL, headers={"Mcp-Session-Id": self.session,
                                            "MCP-Protocol-Version": PROTOCOL}, method="DELETE")
            try:
                with urlopen(request, timeout=5):
                    pass
            except (OSError, URLError):
                pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=120, help="HTTP request timeout in seconds")
    args = parser.parse_args()
    if args.timeout < 1:
        parser.error("--timeout must be positive")
    try:
        root = find_project()
        blender = check_blender()
        print(f"Blender: {blender}", flush=True)
        if not listener_ready():
            process, log_path = start_gateway(root, blender)
            deadline = time.monotonic() + args.timeout
            while not listener_ready():
                if process.poll() is not None:
                    raise RuntimeError(f"HTTP bridge exited. See {log_path}")
                if time.monotonic() > deadline:
                    raise RuntimeError(f"HTTP bridge did not start. See {log_path}")
                time.sleep(0.5)
            print(f"HTTP bridge started. Log: {log_path}", flush=True)
        client = Client(args.timeout)
        try:
            client.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                          "clientInfo": {"name": "monorc-activator", "version": "1.0"}})
            client.request("notifications/initialized", notification=True)
            tools = []
            cursor = None
            seen = set()
            while True:
                page = client.request("tools/list", {"cursor": cursor} if cursor else {})
                tools.extend(page.get("tools", []))
                cursor = page.get("nextCursor")
                if not cursor:
                    break
                if cursor in seen:
                    raise RuntimeError("MCP tools/list returned a repeated cursor.")
                seen.add(cursor)
            names = sorted(tool["name"] for tool in tools)
            print(f"MCP tools ({len(names)}):")
            for name in names:
                print(f"  {name}")
            if "get_scene_info" not in names:
                raise RuntimeError("get_scene_info is missing from the MCP tool list.")
            scene = client.request("tools/call", {"name": "get_scene_info", "arguments": {}})
            if scene.get("isError"):
                raise RuntimeError(f"Blender scene query failed: {scene.get('content')}")
            print("Blender scene query succeeded.")
        finally:
            client.close()
        return 0
    except (RuntimeError, OSError, URLError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Blender MCP activation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
