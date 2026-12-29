"""Install or remove the MonoRC user LaunchAgent for the local HTTP bridge."""
import argparse
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import time

LABEL = "com.monorc.blender-mcp"
SCRIPT = Path(__file__).resolve().with_name("http_bridge.py")
PLIST = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
LOG_DIR = Path.home() / "Library/Logs/MonoRC"


def launchctl(*args, check=True):
    return subprocess.run(["launchctl", *map(str, args)], check=check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "uninstall", "status"])
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("This installer requires macOS.")
    domain = f"gui/{os.getuid()}"
    service = f"{domain}/{LABEL}"
    if args.action == "status":
        return launchctl("print", service, check=False).returncode
    if args.action == "uninstall":
        launchctl("bootout", service, check=False)
        PLIST.unlink(missing_ok=True)
        return 0
    uv = shutil.which("uv")
    if not uv:
        parser.error("Install uv and make it available on PATH first.")
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    env = {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")}
    if os.environ.get("BLENDER_EXE"):
        env["BLENDER_EXE"] = os.environ["BLENDER_EXE"]
    config = {
        "Label": LABEL,
        "ProgramArguments": [str(Path(uv).resolve()), "run", "--script", str(SCRIPT)],
        "EnvironmentVariables": env,
        "RunAtLoad": True,
        "KeepAlive": True,
        "StandardOutPath": str(LOG_DIR / "blender-mcp.log"),
        "StandardErrorPath": str(LOG_DIR / "blender-mcp-error.log"),
    }
    launchctl("bootout", service, check=False)
    with PLIST.open("wb") as output:
        plistlib.dump(config, output)
    # launchd may still be unloading the previous instance after bootout.
    for attempt in range(5):
        result = launchctl("bootstrap", domain, PLIST, check=False)
        if result.returncode == 0:
            return 0
        time.sleep(1)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
