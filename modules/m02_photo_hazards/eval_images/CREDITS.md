# Image credits (m02 eval set)

Real photos: img04 is from Wikimedia Commons (licence read on the file page and the licence URL linked there); img02 is the project owner's own photo. Synthetic images (img01, img03, img05, img06, img07, img08) were generated with Google Gemini, because free-licence photos of these manufacturing-plant scenarios could not be found (two agent searches). They show no real people, places or companies. img05 to img07 were generated on 2026-11-30 and their expected hazards were approved by a safety officer in `labels.json` (gate GP, 2026-11-30). The img02 label was approved by the project owner on 2026-12-21 (reported by her in the session; the safety officer's name and date are not recorded in the repo). img01, img03 and img08 were replaced on 2026-12-22 with new Gemini images (one hazard each; the earlier images were unclear). Their labels were approved by a safety officer on 2026-12-22 (reported by the project owner in the session; the safety officer's name is not recorded in the repo).

| File | Title (Commons) | Author | Licence (licence URL) | Source page | Hazard (approved labels in labels.json) |
|---|---|---|---|---|---|
| img01.jpg | (synthetic) emergency exit obstructed | Generated with Google Gemini, 2026-12-22 (prompt below) | Synthetic, no third-party licence | n/a | Cardboard boxes and a pallet in the marked route in front of an emergency exit. Label approved 2026-12-22 |
| img02.jpg | Sidewalk with damaged paving | Photo taken by the project owner | Own work, no third-party licence | n/a | Raised, broken and uneven paving stones on a sidewalk (trip). Label approved 2026-12-21 |
| img03.jpg | (synthetic) fire extinguisher blocked | Generated with Google Gemini, 2026-12-22 (prompt below) | Synthetic, no third-party licence | n/a | Stacked pallets and crates in front of a column-mounted fire extinguisher. Label approved 2026-12-22 |
| img04.jpg | Safety hazard 4 | Snamorydoolb | CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0) | https://commons.wikimedia.org/wiki/File:Safety_hazard_4.jpg | Large water jug on the floor at a doorway (egress obstruction, trip) |
| img05.jpg | (synthetic) forklift driver, no seatbelt, phone | Generated with Google Gemini | Synthetic, no third-party licence | n/a | Forklift driver on the phone, seatbelt hanging loose |
| img06.jpg | (synthetic) leak over electrical cabinet | Generated with Google Gemini | Synthetic, no third-party licence | n/a | Pipe leaking onto an electrical cabinet, puddle in front |
| img07.jpg | (synthetic) damaged cable at a workstation | Generated with Google Gemini | Synthetic, no third-party licence | n/a | Damaged power cable with exposed copper and tape repair on a workbench |
| img08.jpg | (synthetic) machine guard removed | Generated with Google Gemini, 2026-12-22 (prompt below) | Synthetic, no third-party licence | n/a | Mesh guard taken off a mechanical press and left on the floor; belt drive and gears exposed. Label approved 2026-12-22 |

img04 was downscaled by Wikimedia Commons to 1280 px wide; img02 is 880x463; synthetic images from 2026-11-30 are 1200x896, those from 2026-12-22 are 1152x864 and keep Gemini's provenance metadata (C2PA) unchanged. No identifiable faces, company names or logos were seen on review. The original of img04 is on its source page above.

## Prompts for img01, img03, img08 (Google Gemini, 2026-12-22)

Each prompt was the shared rules followed by one scene.

Shared rules:

> Photorealistic, unedited-looking photograph taken with a smartphone in a working industrial factory (manufacturing hall). Natural indoor lighting, slightly imperfect framing, realistic wear and dust. No people, no text, no logos, no company names, no signs with readable writing. Landscape orientation, 4:3, at least 1200x900 px. Show exactly ONE safety hazard, clearly visible, and nothing else that looks unsafe.

img01, emergency exit route blocked by cartons:

> Scene: a narrow corridor in a factory that leads to an emergency exit door. The door has a green running-man exit symbol, with no readable text. In front of the door and along the corridor floor, a pile of flattened and stacked cardboard boxes and a wooden pallet blocks the path, so that it is not possible to walk through to the door. The rest of the hall is tidy and well lit. The only hazard: the emergency exit route is blocked by cartons.

img03, fire extinguisher blocked:

> Scene: a red wall-mounted fire extinguisher on a concrete column in a factory aisle, at normal height. In front of it, stacked wooden pallets and plastic crates are piled up so that the extinguisher is mostly hidden and cannot be reached quickly. A floor marking of a red square under the extinguisher is partly covered by the pallets. The rest of the area is tidy. The only hazard: access to the fire extinguisher is blocked.

img08, machine without its guard (guard removed):

> Scene: an industrial machine (a generic metal press or a rotating-belt machine) in a factory, with its moving parts visible. The protective guard has been removed and leans against the machine, or lies on the floor next to it. The exposed rotating parts, belt and pulley, are clearly visible and within reach. There is a switched-off control panel but no one operating the machine. The only hazard: the machine runs or can be started without its guard, and exposed moving parts are accessible.

The images do not follow the prompts exactly: in img01 a narrow gap is left beside the pile, so the route is partly, not fully, blocked; the labels describe what the image shows.
