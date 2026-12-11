# Image log

> **Example package notice:** No binary images are generated or committed in this repository. All planned reference sheets and first frames are logged below as `pending` so Stage 5 can populate them without losing traceability. Keep one locked image engine across all seven files; never overwrite a candidate (`v02`, `v03` on retries).

| Image ID | File | Purpose | Engine | Prompt | References attached | Status | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `C001_turnaround` | `refs/C001_turnaround__<engine>__v01.png` | character turnaround | TBD (one engine for whole film) | `image_prompts.en.md#c001_turnaround` / `image_prompts.zh-CN.md#c001_turnaround` | — | pending | Generate first; anchors `SH010` and `SH030` |
| `S001_establishing` | `refs/S001_establishing__<engine>__v01.png` | place establishing | TBD | `image_prompts.en.md#s001_establishing` / `image_prompts.zh-CN.md#s001_establishing` | — | pending | Generate first; anchors glasshouse layout and upper-right light |
| `P001_master` | `refs/P001_master__<engine>__v01.png` | hero-object master | TBD | `image_prompts.en.md#p001_master` / `image_prompts.zh-CN.md#p001_master` | — | pending | Generate first; attached to `SH010` and `SH020` |
| `P002_master` | `refs/P002_master__<engine>__v01.png` | hero-object master | TBD | `image_prompts.en.md#p002_master` / `image_prompts.zh-CN.md#p002_master` | — | pending | Generate first; attached to `SH010`, `SH020`, `SH030` |
| `KF_SH010_first` | `candidates/KF_SH010_first__<engine>__v01.png` | first frame (`SH010`) | TBD | `image_prompts.en.md#kf_sh010_first` / `image_prompts.zh-CN.md#kf_sh010_first` | `C001_turnaround`, `S001_establishing`, `P001_master`, `P002_master` | pending | Approved copy -> `keyframes/SH010.png` |
| `KF_SH020_first` | `candidates/KF_SH020_first__<engine>__v01.png` | first frame (`SH020`) | TBD | `image_prompts.en.md#kf_sh020_first` / `image_prompts.zh-CN.md#kf_sh020_first` | `P001_master`, `P002_master`, `S001_establishing` | pending | Approved copy -> `keyframes/SH020.png` |
| `KF_SH030_first` | `candidates/KF_SH030_first__<engine>__v01.png` | first frame (`SH030`) | TBD | `image_prompts.en.md#kf_sh030_first` / `image_prompts.zh-CN.md#kf_sh030_first` | `C001_turnaround`, `S001_establishing`, `P002_master`, `keyframes/SH010.png` | pending | Approved copy -> `keyframes/SH030.png` |

## Expected count vs. disk

- Expected Stage 5 images: **7** (4 reference sheets + 3 clean first frames copied to `keyframes/SH010.png`, `keyframes/SH020.png`, `keyframes/SH030.png`).
- Present in git: **0** (planning-only repository; no binary media committed). Optional per-shot review boards (`boards/`) are omitted for this 3-shot example.
