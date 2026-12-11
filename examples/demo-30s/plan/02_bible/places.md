# Places

| ID | Name | Time state | Weather / environment | Light | Layout | Main camera direction | Key object positions | Must not change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `S001` | The Hillside Glasshouse (vintage botanical conservatory) | Early dawn, immediately after an autumn rain shower | Rain ending into slow outside drips; cool damp glasshouse interior with faint drifting morning mist; misty dark pine silhouettes softly blurred outside the east glass wall | **Start (`SH010` 0–7.5 s):** Soft diffuse cool slate-blue overcast skylight from upper-right east glass. **Turn (`SH010` 7.5 s -> `SH020`):** Crisp low-angle honey-amber sunrise shaft piercing from upper-right through wet glass. **End (`SH030`):** Warm honey-amber dawn sunlight filling the east wall and mist while shadowed corners retain cool blue-green depth | Narrow arched conservatory running roughly south-to-north: damp dark slate flagstone aisle down the center; tiered wooden shelving with lush green ferns strictly on the **west (screen-left)** wall; weathered pale-oak potting bench running along the **east (screen-right)** glass wall; tall curved dark bottle-green iron ribs framing rain-beaded glass panes overhead and on the right | Camera stays strictly on the **south-west side** of the central aisle looking north-east: `C001` stays on **screen-left**, the oak potting bench and east glass wall stay on **screen-right**, and sunlight always enters from **upper-right** | **East bench (screen-right):** Matte charcoal clay pot with pale camellia bud (`P002`) centered on the weathered oak tabletop, flanked only by empty weathered clay pots in soft background blur. **Overhead right:** Faceted glass prism (`P001`) hanging on a thin dark brass cord from an iron roof rib directly above `P002`. **Left foreground/midground:** Lush green ferns in plain terracotta pots (zero labels or plant tags) | East glass wall must stay on screen-right; light enters strictly from upper-right; ironwork stays dark bottle-green; glass stays rain-beaded throughout; zero modern lamps, signs, chalkboards, or plant tags |

## Spatial Floorplan (Camera-Relative Lock)

```text
                [ Misty Pine Ridge Outside — North / Far Background ]
           =============================================================
           ||  Fern Shelves   |   Damp Slate   |  East Glass Wall     ||
           ||  (Screen-Left)  |     Aisle      |  (Screen-Right)      ||
           ||                 |                |                      ||
           ||   Potted Ferns  |   (C001 Maren) |  [P001 Prism above]  ||
           ||                 |   facing right |  [Oak Potting Bench] ||
           ||                 |       --->     |  [P002 Camellia Pot] ||
           ||                 |                |       <--- Sunlight  ||
           ||                 |    [CAMERA]    |       (Upper-Right)  ||
           =============================================================
```

All three shots occur within 3 meters of the same oak bench, allowing the image model to hold identical iron ribs, rain-beaded glass texture, damp slate tones, and fern foliage across every keyframe.
