# Rx7VeilsideFortune body shell

Body shell extraído de "1997 VeilSide Fortune Mazda RX-7 FD Tokyo
Drift" (https://skfb.ly/pO76p) by VTDAT23, licensed under Creative
Commons Attribution 4.0 (http://creativecommons.org/licenses/by/4.0/).
Weslley modified the original asset: wheels, brakes, interior and
mechanical parts were removed, leaving only the shell, resized and
adapted to 1:10 RC chassis. Full license: `Content/Assets/LICENSE`
(embedded in the game build).

- Extraction script: `.agents/skills/monogame-rc-body-shell/scripts/extract_body_shell.py`
  (parameterized, Blender; scripts never live inside a generated asset).
- `Source/Rx7VeilsideFortune_Shell.blend` — cleaned, normalized shell
  (wheelbase = 1, front +Y, ground z = 0).
- `Runtime/shell.mesh|shell.png|shell.json` — MRC1 mesh, material
  atlas and normalized measures, fit parameters and the generated
  collision capsule (`collision` block, normalized).
- `extraction-report.json` — kept/removed counts by category.

- Body-post trim: `.agents/skills/monogame-rc-body-shell/scripts/trim_body_posts.py`
  (only on cars where exposure is sufficient; dry-run available).

The shell is not referenced from any car manifest. Collision is
generated with the shell: `extract_body_shell.py` derives a
ground-plane capsule from the normalized shell bounds into
`shell.json`, and the game scales it with the same fit as the visual
mesh, replacing the chassis capsule while the shell is mounted
(car-car and car-track). The game
(`Source/Scenes/BodyShell.cs`) adapts it per car at runtime from the
existing manifest data (wheelbase, wheel pivots, tire width).
