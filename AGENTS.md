# Repository agent instructions

## MonoGame RC assets

Use `.agents/skills/monogame-rc-track/SKILL.md` for RC track imports and
`.agents/skills/monogame-rc-car/SKILL.md` for animated RC car imports.
For RC cars, follow Blender → MCP inspection → split assembly → wheel animation → 1:10 scaling → MonoGame RC export → MonoRC integration and runtime validation. Keep pipeline scripts in the corresponding skills. Detect the target content pipeline before registering generated assets.

## Blender work

For mechanical separation, vehicle chassis or animation-ready assemblies, use `.agents/skills/blender-removable-assembly/SKILL.md`. Determine part counts from the supplied model. Preserve originals and validate saved outputs.

Before live Blender work, follow `.agents/skills/blender-mcp-skill/SKILL.md` [Blender-MCP-skill](.agents/skills/blender-mcp-skill/SKILL.md) and run its activation script to verify the HTTP MCP tool list.

The bundled Blender Codex Suite skills are in `.agents/skills/`. Read `blender-core` and the applicable specialist `SKILL.md` files before each stage. Use the Blender MCP server named `blender` for the requested live session. Check the connection first. A headless process only sees saved files.

See `docs/blender-agents.md` for setup, agent configuration and the skill catalog. Keep generated assets and unrelated project changes intact.
