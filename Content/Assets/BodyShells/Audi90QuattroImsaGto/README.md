# Audi90QuattroImsaGto body shell

Extracted with `.agents/skills/monogame-rc-body-shell/scripts/extract_body_shell.py`
from "1989 Audi 90 quattro IMSA GTO" (https://skfb.ly/pQpwQ) by
Dave Love SketchFab, Creative Commons Attribution 4.0. See
`Content/Assets/LICENSE` (embedded in the game) for attribution and the
modification notice: Weslley removed wheels/interior/mechanical parts
and resized the shell to fit 1:10 RC chassis.

Removed 21 objects (interior 18 / 31,434 polygons, wheels 3 / 29,012);
kept 13 shell objects / 139,256 polygons, decimated to 30,636
triangles. Normalized (wheelbase = 1): L 1.695 x W 0.795 x H 0.605.
Collision capsule generated into `Runtime/shell.json`. The shell is
not referenced from any car manifest; the game fits it per car at
runtime. Press **B** in game to cycle body shells (Audi / RX-7).
No scripts live in this asset folder.
