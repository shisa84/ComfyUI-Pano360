---
name: pano360-prompting
description: "Write the text fields of the ComfyUI-Pano360 360 panorama workflows (Krea 2, FLUX.2 Klein 9B, Qwen-Image 2.1) from a single interior photo. Use when asked to prompt, fill in or fix the \"EDIT ME\" fields of photo_to_pano360_krea2, photo_to_pano360_klein or photo_to_pano360_qwen21, or when a generated panorama shows duplicated furniture, odd objects or a bad area behind the camera. Also for the pano360_seam_fix_klein / pano360_seam_fix_krea2 workflows: repairing the left/right seam or an area framed in the 360 viewer."
---

# Prompting the 360 panorama workflows

Each workflow turns one photo into a 2:1 equirectangular panorama. The LoRA trigger sentence is already
in the workflow: write only the "EDIT ME" fields, in English, as plain sentences.

This is a guide, not a recipe: what works depends on the photo format (landscape or portrait), the image
model, the type of room, the photo itself, and the LLM reading this skill. A large model (Claude Opus)
analyses the photo, plans the room and spots defects better than a small local one (Qwen or similar), so
the same instructions can give different prompts and repairs. When a fix does not take, try the other
image model, another seed or another setting rather than repeating it.

Look at the photo first and note: the room type, the materials and colours (floor, walls, ceiling), the
light, and the large unique objects (bed, dining table, TV, sofa group, fireplace, shower, staircase,
chandelier, entrance door).

Then plan the whole room before writing: what is on each side and behind the camera, so that the place
makes sense as a real plan. An entrance hall needs the front door, the staircase and at least one way
further in (a corridor or an opening); a hall with only a staircase and one closed door looks wrong. A
kitchen continues into a dining or living area, not into bare walls.

**Photo format.** A landscape photo is much easier than a portrait one. At the usual field of view a
landscape photo covers about 25 % of the panorama width, a portrait photo about 18 %: with a portrait the
model invents 82 % of the width, and duplicates and odd architecture are much more frequent. Expect to
need more seeds and area repairs with a portrait photo.

| Workflow | Model + LoRA | Fields to write |
|---|---|---|
| `photo_to_pano360_krea2` | Krea 2 Turbo + `krea2_oedit_360_erp_outpaint_lora_v1` | Scene, Style only, Back |
| `photo_to_pano360_klein` | FLUX.2 Klein 9B + `flux-2-klein-9B-360-erp-outpaint-lora_V1` | Scene, Style only, Back |
| `experimental/photo_to_pano360_qwen21` | Qwen-Image 2.1 + `pano360_qwen21_edit_v1` | Scene, Style only, Back |

All three run a second pass: the panorama is turned by 180 degrees, the middle third (what is behind the
camera, around the left/right seam) is regenerated from Style only + Back, then turned back.

## Krea 2 (two passes)

These LoRAs repeat what they see in the photo. Pass 1 tends to put a copy of the main furniture behind
the camera; pass 2 regenerates that back area. The three fields have different jobs.

**Scene** (pass 1) — four sentences, in this order:

1. Style: room type, materials, colours, light.
2. Unique objects: `Only one <object> and only one <object> in the whole room, the ones in the image.`
3. Sides: `On both sides of the image the <material> walls simply continue, plain and empty.`
4. Back: `Behind the camera: a <material> wall with one <door>.`

**Style only** (pass 2) — one sentence with materials, colours and light, and nothing else.
Do not name furniture, and do not name the room by its furniture: write "interior" or "interior hall",
not "dining room" or "bedroom". Naming an object here brings the duplicate back behind the camera.

**Back** (pass 2) — what replaces the green band:
`The green area is a plain <material> wall with one <door> and empty <floor> in front of it.`
Ask for one door at most; the area may already contain one.

Example (dark dining room; this set removed the second table and second fireplace):

- Scene: `A dark luxury dining room, black marble floor, rough slate stone, bronze panels, walnut ceiling, warm amber lighting. Only one dining table and only one fireplace in the whole room, the ones in the image. On both sides of the image the walls simply continue with the same materials, plain and empty. Behind the camera: a long black marble wall with one bronze door.`
- Style only: `A dark luxury interior hall, black marble floor, rough slate stone, bronze panels, walnut ceiling, warm amber lighting.`
- Back: `The green area is a plain black marble wall with one bronze door and empty black marble floor in front of it.`

Known limits, not fixed by prompting so far:

- A duplicate right next to the photo (second bed, second TV wall) comes from pass 1 and is outside the
  area pass 2 regenerates. It is most frequent with portrait photos.
- Decoration words become objects: "cherry blossom decorations" produced a full tree. Leave small
  decorations out of every field.
- Saying "no table" did not prevent a table. Describe what should be there instead.

## FLUX.2 Klein 9B (two passes)

The three fields are written exactly like the Krea 2 ones (Scene = same four sentences; Style only;
Back starting with `The green area is ...`). The negative prompt is fixed in the workflow.

Klein duplicates furniture less than Krea 2, but it leaves the invented walls bare and redraws the
photo instead of keeping it pixel for pixel (the photo can come out smaller). If the room should not look
empty, name one or two large elements in Back, but only elements the photo does not already show: a dining
area in Back next to the dining table of the photo gave a second dining area.

The sentence "the walls simply continue, plain and empty" made a dark kitchen almost entirely wood (walls
and ceiling). Describing one distinct element per side worked: "the stone wall turns the corner on the
left; on the right a dining area with a table, black leather chairs and a brass pendant; behind the
camera a living area with a sofa and a floor-to-ceiling night window", plus "only one island and only one
wine wall".

Klein does not follow left/right placement well with a portrait photo: in 8 seeds out of 8 it ignored
"to the right, a corridor" and put the front door on another side than asked. It does follow "Behind the
camera: the front entrance door". Ask in Scene only for what it does reliably (the material that
continues, the back), and add a missing corridor or opening afterwards with an area repair.

Put the door only in Back. With Klein, sentence 4 of Scene must stay `Behind the camera: a plain <material> wall.`:
a door there is drawn in pass 1 next to the photo, and pass 2 then adds the Back door, giving two or three
doors. Also leave out of Scene and Style any material that only covers one wall of the photo (a wood panel
wall behind a bed): Klein spreads it as a strip inside the other walls. Name only the material that should
continue all around, and write `the <material> walls simply continue unbroken, plain and empty`.
Tested on a dark bedroom (stone walls, walnut wall behind the bed): door in Scene + walnut in Style gave two
doors and a walnut strip in the stone; door only in Back and no walnut gave one door behind the camera.

## Qwen-Image 2.1 (two passes, photo given directly) - experimental

Results are often incoherent: pass 1 invents volumes that make no sense around the photo (glass
cylinders, stone pillars, doors stuck to columns), and no prompt fixed it. Pass 2 only repairs the seam
and the area behind the camera. When the user wants a usable panorama, recommend Klein or Krea 2.

**Scene** (pass 1). The workflow prepends
`Transform this set of images into an equirectangular 360 panorama. Scene:`.

Write a single sentence of about 15 to 35 words: the place and its main features first, then the
lighting, optionally the mood. Describe the whole surrounding space, not only what the photo shows.
Do not use `<image1>` references or edit instructions ("keep", "fill", "extend").

Example: `A dark luxury dining room with black marble floor, rough slate stone walls, bronze panels and a walnut ceiling, a single dining table and a bronze door behind the viewer, lit by warm amber lights.`

**Style only** and **Back** (pass 2): written like the Krea 2 ones. Back starts with `The green area is ...`:
pass 2 uses Qwen-Image 2.1 without the 360 LoRA as an editor that fills the green band, and the workflow
wraps the two fields in "Fill the green area ..." and "Match the lighting ...".

Pass 2 tends to repeat a striking material of pass 1 (a rough stone wall came back as a stone pillar in
the band). If that happens, name a plain material in Back or change the pass 2 seed.

This is the weakest of the three for pass 1: invented areas come out dark, soft or with odd panels.
Removing the door, asking for even lighting, and rendering at 2048x1024 were tried and did not fix it, so
do not spend prompt iterations on those; switch to Krea 2 or Klein instead.

## Field of view (`h_fov_deg`, Krea 2 and Klein)

Set it with the prompt: 90 for a normal interior photo, 110 for a wide-angle one, 65 to 75 for a portrait
photo. A larger value makes the photo cover more of the panorama and leaves less to invent.

The true lens value is often too small. A landscape kitchen at its real 74° gave a second kitchen behind
the camera with Krea 2, 90 was clean. A portrait hall at its real 53° gave three chandeliers and two
entrances; 65 was the usable value with Krea 2, and 75 gave Klein the cleanest walls.

## Seam fix workflows (repair the seam or a framed area)

`pano360_seam_fix_klein` / `pano360_seam_fix_krea2` regenerate one green area of an existing panorama:
the left/right seam, or, with **EDIT ME - Repair the viewer frame** on true, the area inside the white
frame of the loader's 360 viewer. That toggle defaults to false (seam): check it first when the green
preview shows a full-height band instead of the frame.

- **Style only**: materials, colours and light, no room type. "A dark luxury bathroom" made Krea 2 put a
  toilet in the spare space; "Dark luxury interior, black marble walls and floor ..." did not.
- **What replaces the green area**: start with "The green area is ...". Describe the whole area, not only
  the new object: the object, then the wall and floor around it, with the wall's shape where it matters
  (a corner, where a vertical LED strip is), then end with "Nothing else." The model fills any spare green
  with an object typical of the room and invents corners or light strips when the wall is not described.
  Example (plant replacing a table with candles):
  "The green area is a tall banana plant in a round black stone pot standing on the black marble floor.
  Behind and beside it: a plain black marble wall with a thin vertical warm LED strip, and empty black
  marble floor. Nothing else."
- Frame the whole object to remove, with some margin: a frame edge across an object leaves part of it.
  `frame_grow` (24 px) on the repair node paints a ring around the frame so the soft edge of the paste
  falls outside it; 48 also erased neighbouring objects.
- The negative prompt does nothing (both run at CFG 1). The KSampler is on randomize: set it to fixed to
  compare two prompts or settings on the same seed.
- **Try both models, and 2 or 3 seeds each.** Neither is always better for repairs: on a portrait hall
  Krea 2 drew a clean corridor and a straight wall where Klein left a half-transparent wall and zigzag
  panels, while Klein fixed a broken panel line and a ceiling band better than Krea 2. The repair model
  does not have to match the model that made the panorama, but say which one was used if it matters.
  Times on an RTX 5050: Klein repair 20 to 50 s, Krea 2 repair 60 to 85 s.
- **Frame shape.** For anything tall (a corridor, a door, a staircase) use a portrait frame (768 x 1024)
  that goes from the floor to the ceiling. A landscape frame whose bottom edge crossed the corridor floor
  left a ghost of the old wall over the floor. For a small detail use a small frame (FOV about 30,
  `frame_grow` about 12): a FOV 70 frame aimed at a ceiling band repainted the whole ceiling. Near the
  ceiling or floor (pitch above about 50°) a frame covers a much wider part of the panorama than it seems.
- **Describe the geometry of walls**, not only their material: "one flat straight walnut wall, all in one
  plane, meeting the rough stone wall in a clean straight vertical corner". Without it the model adds
  panels that jut out over the next wall, or zigzag walls.
- **A repair can add objects**: a rug repair added an armchair, a wall repair added a bench. Ask for
  "empty floor" where nothing should stand, and check what the repair removed around the frame too.
- **One opening at a time**: a corridor added next to an existing passage gave "two passages side by side",
  which makes no sense. Remove or turn the old opening into a wall in the same repair.
- When a panorama needs more than three or four repairs and still has odd architecture, generate it again
  (new seeds, simpler Scene, other FOV) and repair only what is missing. Stacking repairs on a bad base
  (a mirror reflecting a room that does not exist, a recess, a door moved around) did not converge.

## Checking a result

Do not judge from the flat 2:1 image alone. Look at perspective views all around (every 45° of yaw, and
up toward the ceiling), and zoom on every repaired area. Check for:

- Duplicates: a second table, chairs, island, staircase, chandelier, entrance door, passage, kitchen.
- Architecture that cannot exist: zigzag walls, a panel jutting out over another wall, two openings side by
  side, a mirror showing a room that is not there, a small useless recess, a closed door with nothing
  around it, furniture glued together (a wooden table touching a marble block), a ceiling band that stops.
- Repair traces: half-transparent walls (ghosting), a line that stops in the middle of a panel, a change of
  light or colour at the frame edge.
- The plan: can one walk somewhere from this room (door, corridor, opening), and is the front door where
  it was asked?

## When a result is wrong

| Symptom | Change |
|---|---|
| Copy of the main furniture behind the camera (Krea 2) | Remove every furniture and room-type word from Style only and Back |
| Two doors behind the camera (Krea 2) | Drop the door from Back, or from sentence 4 of Scene |
| Duplicate next to the photo | Add the object to the "Only one ..." sentence; if it stays, try another seed or Klein |
| Unwanted object (tree, statue, rug) | Find the word that names or suggests it and delete it |
| Walls too bare (Klein) | Name one or two large elements in Back |
| Whole room in one material (Klein) | Replace "walls continue plain" by one distinct element per side |
| Portrait photo full of odd walls and duplicates | Raise the FOV (65 to 75), try more seeds, then repair |
| Corridor or door ignored, or on the wrong side (Klein) | Add it with an area repair, portrait frame floor to ceiling |
| Ghost wall or zigzag after a repair | Redo it with the other model, a frame that covers the whole object, wall geometry described |
| Repair repainted too much | Smaller frame and lower `frame_grow` |
| Left/right seam still visible | Check that the pass 2 group is not bypassed; try another pass 2 seed |
