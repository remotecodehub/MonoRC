# Blender agents

## Workflow

Request separation of any supplied Blender model using `blender-removable-assembly`. For example, “Separate the removable parts in /path/to/model.blend, detect the count automatically, and save the assembly and individual files.” The skill uses the model as evidence and reports confirmed parts and unresolved boundaries. No preset count is required.

The shared skill lives at `.agents/skills/blender-removable-assembly/SKILL.md`. The bundled suite is under `.agents/skills/`, including each skill's scripts and references. Read the applicable specialist instructions at each stage. The Claude wrapper points to the same workflow. Other agents can read these files through `AGENTS.md`.

## MCP setup

Before live Blender work, run the shared activation skill at
`.agents/skills/blender-mcp-skill/SKILL.md`. Its script requires `blender` on PATH
and the MCP for Blender add-on installed in that Blender. It starts the HTTP
bridge when needed, lists the tools returned by `tools/list`, and queries the
live scene. Run it from the repository root.

```bash
python .agents/skills/blender-mcp-skill/scripts/activate_blender_mcp.py
```


The project includes Blender MCP configuration for the following clients.

| Client | Configuration |
| --- | --- |
| Codex | `.codex/config.toml` |
| Claude Code | `.mcp.json` |
| GitHub Copilot CLI | `.mcp.json` |
| GitHub Copilot in VS Code | `.vscode/mcp.json` |
| OpenCode | `opencode.json` |

All clients use Streamable HTTP at `http://127.0.0.1:8765/mcp`. The project bridge translates MCP HTTP to the Blender add-on's local socket on port 9877. The add-on socket itself is not an HTTP endpoint.

Install Blender, `uv`, and the matching MCP for Blender add-on. The bridge pins `mcp-for-blender==2.7.0`. To install its add-on, first back up any existing add-on and use `uvx --from mcp-for-blender==2.7.0 mcp-for-blender install-addon`. Enable **MCP for Blender** in Blender Preferences.

On macOS, install the shared user LaunchAgent from the repository root

```bash
python3 .agents/skills/blender-mcp-skill/scripts/manage_macos_bridge.py install
```

The HTTP listener runs at login. The first MCP request starts Blender if no Blender instance is running, then waits for its add-on to connect. The startup script enables the add-on in the new UI session. If Blender is already open without a live add-on, configure the MCP for Blender add-on with bind address `localhost` and port `9877`, then start the server in the 3D Viewport sidebar. The bridge avoids opening a duplicate instance. A cold start can take up to 45 seconds.

For other systems, or without a LaunchAgent, start the listener in a terminal before activating MCP

```bash
uv run --script .agents/skills/blender-mcp-skill/scripts/http_bridge.py
```

Use `BLENDER_EXE` to select a Blender executable if automatic detection fails. For the macOS service set it in the environment before installing the LaunchAgent. Restart or reload the agent client and approve the project MCP configuration if prompted. Codex requires a trusted project. The HTTP listener needs to be running for an HTTP client to connect. The LaunchAgent supplies that listener on macOS.

Check or remove the macOS service with

```bash
python3 .agents/skills/blender-mcp-skill/scripts/manage_macos_bridge.py status
python3 .agents/skills/blender-mcp-skill/scripts/manage_macos_bridge.py uninstall
```

Logs are in `~/Library/Logs/MonoRC/`. Blender launch output is in the system temporary directory as `monorc-blender-start.log`. Reinstall the LaunchAgent if the repository moves. Removing the service does not close Blender.

## Read-only inventory

Run from the repository root with Blender on PATH.

```bash
blender -b /path/to/model.blend --python-exit-code 1 -P .agents/skills/blender-removable-assembly/scripts/inspect_model.py -- --islands --output /path/to/new-inventory.json
```

Omit `--islands` for a faster pass. The output path must be new. The script does not modify the scene or infer a final part count. Connected components can overcount or undercount functional parts. Use MCP to inspect unsaved live scenes and confirm candidate boundaries visually.

## Suite provenance

The bundled suite was copied from the installed Blender Codex Suite 1.0.0 plugin. Its plugin manifest declares MIT and credits arjun988/blender-skills and el4cteo/blender-skills. Suite files and supporting resources are included. The MCP check instructions were translated into English for this project. Other suite files retain their original content. The project workflow and agent instructions are in English. Update the copied suite deliberately when changing plugin versions and review changes before committing.

## Bundled suite catalog

- `analog-found-footage-horror`
- `animation`
- `anime-style`
- `apocalypse-worlds`
- `archviz`
- `asset-optimization`
- `biome-worlds`
- `blender-addon-development`
- `blender-animation`
- `blender-asset-qa`
- `blender-camera-framing`
- `blender-character-rigging`
- `blender-clothing`
- `blender-compositing`
- `blender-core`
- `blender-director`
- `blender-environment-kits`
- `blender-export-pipelines`
- `blender-facial-shapekeys`
- `blender-game-optimization`
- `blender-gaussian-splats`
- `blender-geometry-nodes`
- `blender-hair-grooming`
- `blender-hardsurface-modeling`
- `blender-lighting-lookdev`
- `blender-mcp-check`
- `blender-modeler`
- `blender-pbr-materials`
- `blender-pipeline-automation`
- `blender-rendering`
- `blender-retopology-uv`
- `blender-scene-setup`
- `blender-sculpting`
- `blender-simulation`
- `blender-stylized-npr`
- `blender-texture-baking`
- `blender-video-editing`
- `blender-weather-fx`
- `body-horror-style`
- `brutalist-mood`
- `camera-cinematography`
- `cartoon-style`
- `character-archetypes`
- `character-artist`
- `chibi-style`
- `cloth-sim`
- `collision-proxy`
- `comic-book-style`
- `compositing`
- `cosmic-eldritch-horror`
- `cozy-wholesome-mood`
- `creature-artist`
- `dark-gritty-mood`
- `dream-surreal-mood`
- `dream-weirdcore-style`
- `environment-artist`
- `export-pipeline`
- `fantasy-worlds`
- `folk-horror-style`
- `frutiger-aero-style`
- `genre-action-combat`
- `genre-card-party-idle`
- `genre-metroidvania-roguelike`
- `genre-narrative-vn`
- `genre-open-world-sandbox`
- `genre-puzzle-platformer`
- `genre-racing-sports`
- `genre-rpg`
- `genre-shooter`
- `genre-soulslike`
- `genre-stealth`
- `genre-strategy-sim`
- `genre-survival`
- `geometry-nodes`
- `godot-export`
- `hair-groom`
- `hand-painted-style`
- `hard-surface`
- `hd-2d-style`
- `historical-worlds`
- `horror-style`
- `indie-horror-aesthetics`
- `isometric-style`
- `lighting`
- `liminal-space-style`
- `lod-pipeline`
- `lookdev`
- `lowpoly-style`
- `manga-style`
- `mascot-puppet-horror`
- `materials`
- `meshy-3d`
- `minimalist-style`
- `neon-retrofuturism`
- `noir-style`
- `painterly-style`
- `physics-sim`
- `pixel-art-style`
- `procedural-modeling`
- `prop-artist`
- `psx-horror-style`
- `qa-review`
- `realistic-style`
- `rendering`
- `retopology`
- `retro-16bit-style`
- `retro-8bit-style`
- `rigging`
- `scene-assembly`
- `sci-fi-punk-worlds`
- `sculpting`
- `set-dressing`
- `stop-motion-craft-style`
- `stylized-style`
- `texture-workflow`
- `unity-export`
- `unreal-export`
- `uv-workflow`
- `vector-style`
- `vegetation-artist`
- `vehicle-artist`
- `vfx-fx`
- `visual-console-eras`
- `voxel-style`
