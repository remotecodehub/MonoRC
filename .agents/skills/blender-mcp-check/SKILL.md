---
name: blender-mcp-check
description: "Check the connection between the agent, Blender MCP and the active Blender session on Linux, Windows or macOS."
---

# Blender MCP health check

Use this skill to verify the Blender bridge before accessing a live scene.

1. Call a read-only scene query through the `blender` MCP server.
2. If the connection fails, check that Blender is open and the compatible MCP for Blender add-on is installed and enabled.
3. In the 3D Viewport, open the sidebar with N, find the MCP for Blender panel and start the server.
4. Check that `uvx` is available on the agent's PATH.
5. Report the connection status, detected Blender version and scene objects. If unavailable, state the limitation before using a saved-file workflow.
