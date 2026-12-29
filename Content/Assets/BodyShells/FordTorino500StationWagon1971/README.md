# FordTorino500StationWagon1971 body shell

"Ford Torino 500 Station Wagon 1971" (https://skfb.ly/pvJAq) by Nieve5677, Creative Commons Attribution 4.0 (http://creativecommons.org/licenses/by/4.0/). Weslley modified the original asset for MonoRC: wheels, brakes, interior and mechanical parts were removed, leaving only the body shell, resized/adapted to 1:10 RC. Full license in `Content/Assets/LICENSE` (embedded in the game).

- Removed: none; stripped faces inside kept objects: {'wheels_brakes': 35158, 'interior': 18807}.
- Kept 1 objects / 358710 polygons, decimated to 49506 runtime triangles.
- Normalized (wheelbase = 1): L 1.683 x W 0.629 x H 0.445; source frame {'widthAxis': '-x', 'frontAxis': '-z', 'upAxis': '-y'}.
- `Runtime/shell.json` is this shell's own manifest (schema v2): attribution, normalized measures, fit, generated collision capsule and livery preparation (materials/atlas/UV). It binds to no chassis and is not referenced from any car manifest; the game catalogues shells from these manifests and the B key cycles them.
- No scripts in this asset; generation scripts live in `.agents/skills/monogame-rc-body-shell/scripts/`.
