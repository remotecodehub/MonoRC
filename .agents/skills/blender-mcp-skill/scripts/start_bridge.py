"""Run inside a newly launched Blender UI to start its MCP add-on."""
from pathlib import Path
import traceback
import bpy

LOG = Path.home() / "Library/Logs/MonoRC/blender-ui-start.log"


def log(message):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as output:
            output.write(message + "\n")
    except OSError:
        print(message, flush=True)


def start_bridge():
    log("Starting Blender MCP add-on.")
    try:
        if "blender_mcp" not in bpy.context.preferences.addons:
            bpy.ops.preferences.addon_enable(module="blender_mcp")
        addon = bpy.context.preferences.addons.get("blender_mcp")
        if addon is None or bpy.context.scene is None:
            log("Waiting for Blender scene and add-on preferences.")
            return 1.0
        preferences = addon.preferences
        preferences.bind_address = "localhost"
        preferences.port = 9877
        preferences.auto_start_server = True
        result = bpy.ops.blendermcp.start_server()
        log(f"Start result: {result}; running: {bpy.context.scene.blendermcp_server_running}")
    except Exception:
        log(traceback.format_exc())
    return None


log("Blender startup script loaded.")
bpy.app.timers.register(start_bridge, first_interval=1.0, persistent=True)
