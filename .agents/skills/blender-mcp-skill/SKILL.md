---
name: blender-mcp-skill
description: "Activate the project Blender MCP bridge and verify its HTTP tools. Use before interacting with a live Blender scene or when Blender MCP is unavailable."
---

# Activate Blender MCP

Run [scripts/activate_blender_mcp.py](scripts/activate_blender_mcp.py) before the first live Blender operation in a session, or when the MCP connection stops working.

From the repository root

```bash
python .agents/skills/blender-mcp-skill/scripts/activate_blender_mcp.py
```

Use `python3` where required. Blender must be available as `blender` on PATH and the MCP for Blender add-on must be installed in that Blender installation. The project HTTP bridge also requires `uv` on PATH when it needs to start. The script starts the local bridge if needed, requests the MCP endpoint to trigger Blender startup, lists the tools exposed over HTTP, and checks the live scene.

Use the configured `blender` MCP tools after successful validation. If the client has not loaded them, reconnect or reload its MCP configuration. The script cannot register tools inside an already running agent client.

If Blender is already open without a live add-on, enable **MCP for Blender** in Preferences and start it from the 3D Viewport sidebar using port 9877 and bind address `localhost`. The bridge avoids opening a duplicate Blender instance. Read the reported error and bridge log if activation fails. Do not replace an unsaved Blender scene to fix connectivity.

The HTTP endpoint is `http://127.0.0.1:8765/mcp`. See `docs/blender-agents.md` for the macOS LaunchAgent and manual bridge setup.
