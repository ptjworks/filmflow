# Keyframe review (stage 5 gate)

> **Status:** `pending — keyframes not generated in this example`. Check every candidate against this list before copying approved frames into `keyframes/`.

## Checklist per frame

- **Anatomy:** arm and finger count, relaxed hands at sides in `SH010`, hands out of frame below bottom edge in `SH030`, zero stray hands in `SH020`.
- **Face:** natural, unstrained, matches `C001_turnaround` across both `SH010` and `SH030`.
- **Story function:** `SH010` is still cool overcast (no sunrise beam yet); `SH020` shows the first honey-amber ray hitting `P001`; `SH030` shows warm sunlight reaching `P002` and Maren's right cheek just before her smile.
- **Screen direction and eyeline:** Maren screen-left facing right; east glass and bench screen-right; light strictly from upper-right; wet droplets still visible on glass in `SH030`.
- **Cause -> effect:** no result shown before its cause (no golden beam in `SH010` frame 0; no full bloom in `SH020`).
- **Stray items:** zero readable text, plant stakes, chalkboards, logos, or extra tools.
- **Red marks:** no unexplained red blemishes on face or apron.
- **Identity and hero objects:** `C001` checked against `C001_turnaround`; `P001` against `P001_master`; `P002` against `P002_master`.
- **Clean surface:** no generated film grain or noisy texture that will shimmer in Stage 8 video generation.

| Shot | Candidate | Anatomy | Face | Story | Direction | Cause -> effect | Stray items | Red marks | Identity | Hero objects | Decision | Approved file |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `SH010` | `KF_SH010_first__<engine>__v01` | pending | pending | pending | pending | pending | pending | pending | pending | pending (`P001`, `P002`) | pending | `keyframes/SH010.png` |
| `SH020` | `KF_SH020_first__<engine>__v01` | n.a. (no person) | n.a. | pending | pending | pending | pending | n.a. | n.a. | pending (`P001`, `P002`) | pending | `keyframes/SH020.png` |
| `SH030` | `KF_SH030_first__<engine>__v01` | pending | pending | pending | pending | pending | pending | pending | pending | pending (`P002`) | pending | `keyframes/SH030.png` |

Local fix rule: edit with a single reference and patch back only the fixed region; never regenerate an otherwise approved frame.
