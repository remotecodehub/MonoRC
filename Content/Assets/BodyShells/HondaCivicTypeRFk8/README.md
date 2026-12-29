# HondaCivicTypeRFk8 body shell

"Honda Civic Type R FK8" (https://skfb.ly/pPntO) by Nieve5677, Creative Commons Attribution 4.0 (http://creativecommons.org/licenses/by/4.0/). Weslley modified the original asset for MonoRC: wheels, brakes, interior and mechanical parts were removed, leaving only the body shell, resized/adapted to 1:10 RC. Full license in `Content/Assets/LICENSE` (embedded in the game).

- Removed: interior 2 objects/2848 polygons, wheels_brakes 8 objects/123496 polygons; stripped faces inside kept objects: {'mechanical': 30245, 'interior': 52887}.
- Kept 23 objects / 107554 polygons, decimated to 30115 runtime triangles.
- Normalized (wheelbase = 1): L 1.566 x W 0.758 x H 0.432; source frame {'widthAxis': '-x', 'frontAxis': '-y', 'upAxis': '+z'}.
- `Runtime/shell.json` is this shell's own manifest (schema v2): attribution, normalized measures, fit, generated collision capsule and livery preparation (materials/atlas/UV). It binds to no chassis and is not referenced from any car manifest; the game catalogues shells from these manifests and the B key cycles them.
- No scripts in this asset; generation scripts live in `.agents/skills/monogame-rc-body-shell/scripts/`.
