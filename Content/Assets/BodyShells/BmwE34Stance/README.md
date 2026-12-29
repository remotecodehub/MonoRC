# BmwE34Stance body shell

"BMW E34 [stance style]" (https://skfb.ly/oIEuv) by Myedsu, Creative Commons Attribution 4.0 (http://creativecommons.org/licenses/by/4.0/). Weslley modified the original asset for MonoRC: wheels, brakes, interior and mechanical parts were removed, leaving only the body shell, resized/adapted to 1:10 RC. Full license in `Content/Assets/LICENSE` (embedded in the game).

- Removed: interior 1 objects/1296 polygons, wheels_brakes 8 objects/51920 polygons; stripped faces inside kept objects: none.
- Kept 7 objects / 13822 polygons, decimated to 21984 runtime triangles.
- Normalized (wheelbase = 1): L 1.566 x W 0.644 x H 0.422; source frame {'widthAxis': '+x', 'frontAxis': '+y', 'upAxis': '+z'}.
- `Runtime/shell.json` is this shell's own manifest (schema v2): attribution, normalized measures, fit, generated collision capsule and livery preparation (materials/atlas/UV). It binds to no chassis and is not referenced from any car manifest; the game catalogues shells from these manifests and the B key cycles them.
- No scripts in this asset; generation scripts live in `.agents/skills/monogame-rc-body-shell/scripts/`.
