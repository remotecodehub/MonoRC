# ToyotaGrYarisRallyWrc body shell

"Toyota GR Yaris Rally WRC | www.vecarz.com" (https://skfb.ly/psBBM) by vecarz, Creative Commons Attribution 4.0 (http://creativecommons.org/licenses/by/4.0/). Weslley modified the original asset for MonoRC: wheels, brakes, interior and mechanical parts were removed, leaving only the body shell, resized/adapted to 1:10 RC. Full license in `Content/Assets/LICENSE` (embedded in the game).

- Removed: interior 10 objects/74460 polygons, mechanical 1 objects/10178 polygons, non_shell 1 objects/80 polygons, wheels_brakes 4 objects/33092 polygons; stripped faces inside kept objects: none.
- Kept 19 objects / 113642 polygons, decimated to 45455 runtime triangles.
- Normalized (wheelbase = 1): L 1.534 x W 0.760 x H 0.537; source frame {'widthAxis': '+x', 'frontAxis': '+y', 'upAxis': '+z'}.
- `Runtime/shell.json` is this shell's own manifest (schema v2): attribution, normalized measures, fit, generated collision capsule and livery preparation (materials/atlas/UV). It binds to no chassis and is not referenced from any car manifest; the game catalogues shells from these manifests and the B key cycles them.
- No scripts in this asset; generation scripts live in `.agents/skills/monogame-rc-body-shell/scripts/`.
