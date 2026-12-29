# DodgeChallengerConcept2006 body shell

"2006 | Dodge Challenger Concept" (https://skfb.ly/pRDry) by kevin (ケビン), Creative Commons Attribution 4.0 (http://creativecommons.org/licenses/by/4.0/). Weslley modified the original asset for MonoRC: wheels, brakes, interior and mechanical parts were removed, leaving only the body shell, resized/adapted to 1:10 RC. Full license in `Content/Assets/LICENSE` (embedded in the game).

- Removed: interior 64 objects/49932 polygons, mechanical 9 objects/1528 polygons, wheels_brakes 33 objects/60454 polygons; stripped faces inside kept objects: none.
- Kept 60 objects / 32571 polygons, decimated to 22798 runtime triangles.
- Normalized (wheelbase = 1): L 1.582 x W 0.694 x H 0.400; source frame {'widthAxis': '-x', 'frontAxis': '-y', 'upAxis': '+z'}.
- `Runtime/shell.json` is this shell's own manifest (schema v2): attribution, normalized measures, fit, generated collision capsule and livery preparation (materials/atlas/UV). It binds to no chassis and is not referenced from any car manifest; the game catalogues shells from these manifests and the B key cycles them.
- No scripts in this asset; generation scripts live in `.agents/skills/monogame-rc-body-shell/scripts/`.
