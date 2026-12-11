# Reference matrix

Maps every shot's primary clean first frame (approved at Stage 5 into `keyframes/<id>.png`) and every reference sheet attached during Stage 5 image generation. Every recurring hero object (`P001`, `P002`) has its own master reference attached to every request that shows it.

| Shot | First frame | Last frame | Characters | Place | Props / hero objects | Pose / expression | Why | Not to be used as primary input |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SH010` | `KF_SH010_first` (`keyframes/SH010.png`) | — | `C001_turnaround` | `S001_establishing` | `P001_master`, `P002_master` | Not needed (calm neutral standing profile covered by `C001_turnaround`) | Locks Maren's face, low bun, ochre apron, and slate-blue shirt inside the exact screen-left/right glasshouse aisle and rain-beaded overcast light state | Any board with text, multi-panel grid, or labeled turnaround sheet |
| `SH020` | `KF_SH020_first` (`keyframes/SH020.png`) | — | — (no character) | `S001_establishing` | `P001_master`, `P002_master` | — | Locks the single clear teardrop prism geometry, thin dark brass cord, rain-beaded east glass bokeh, and matte charcoal camellia pot (`P002`) | Any multi-angle prop sheet, board with captions, or split panel |
| `SH030` | `KF_SH030_first` (`keyframes/SH030.png`) | — | `C001_turnaround` | `S001_establishing` | `P002_master` | Cross-check against approved `keyframes/SH010.png` | Locks Maren's identical facial structure, hair bun, and wardrobe from `SH010` alongside `P002` in lower-right foreground and warm golden sunrise light | Any contact sheet, annotated board, or raw `SH010` frame (wrong scale and lighting) |

## Three-shot scaling note

With one character, two quiet facial states, zero complex hand poses, and one single-axis glasshouse, this example scales Stage 5 support sheets down to **four focused references** (`C001_turnaround`, `S001_establishing`, `P001_master`, `P002_master`) plus **three approved clean first frames** (`keyframes/SH010.png`, `keyframes/SH020.png`, `keyframes/SH030.png`). Optional per-shot review boards (`plan/05_keyframes/boards/`) are omitted as unnecessary overhead for three shots.
