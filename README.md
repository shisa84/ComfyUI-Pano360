# ComfyUI-Pano360

ComfyUI nodes and workflows for 360° equirectangular panoramas (2:1): make one from a single photo, repair its
left/right seam, look around in it, and take normal camera photos or a sheet of views from it.

**Live demo:** [YouTube playlist](https://www.youtube.com/playlist?list=PLFpH7vwlbvHc)

## Installation

```
cd ComfyUI/custom_nodes
git clone https://github.com/shisa84/ComfyUI-Pano360
```

Restart ComfyUI. The nodes need no extra Python package. The workflows use other custom nodes and models:
each workflow has a note listing them with download links.

## Nodes

All nodes are in the `image/360` category.

### Photo -> 360 canvas (perspective warp) — `PerspToERPCanvas`

Projects a normal photo onto a 2:1 equirectangular canvas, at the place and size a camera with the given field of
view would cover. Everything else is pure green (#00FF00), ready for a 360 outpaint LoRA.

| Input | Default | |
|---|---|---|
| `image` | | the photo |
| `width`, `height` | 1440 × 720 | canvas size (keep 2:1) |
| `h_fov_deg` | 90 | horizontal field of view of the photo: ~70 phone, ~90 interior shot, ~110 ultra-wide. Larger = the photo covers more of the panorama |
| `pitch_deg` | 0 | camera tilt: positive if the photo looks up |

| Output | |
|---|---|
| `canvas` | the photo on the green canvas |
| `photo_mask` | white where the photo is |

### 360 Roll 180 (+ green back band) — `ERPRoll`

Turns a panorama by 180°: what was behind the camera (the left/right seam) moves to the middle. Applying it twice
gives the original back.

| Input | Default | |
|---|---|---|
| `image` | | a 2:1 panorama |
| `green_band` | 0 | width (fraction of the image) of a green band painted in the middle after the turn, for a LoRA to regenerate the area behind the camera. 0 = only turn |

Output: the turned image.

### 360 Repair area: turn to the middle + green — `ERPRepairArea`

Prepares an area of a panorama for a 360 outpaint LoRA: turns the panorama so the area is in the middle, away from
the left/right edges, and paints it green.

| Input | Default | |
|---|---|---|
| `image` | | a 2:1 panorama |
| `frame` | left/right seam | **left/right seam**: turn by 180° and paint a band over the seam. **viewer frame**: turn so `frame_mask` is in the middle and paint it |
| `seam_band` | 0.34 | width (fraction of the image) of the band over the seam |
| `frame_grow` | 24 | viewer frame: pixels painted green around the frame too, so the soft edge of the paste falls outside it |
| `frame_mask` | | optional: the `frame_mask` output of Load 360 Image |

| Output | |
|---|---|
| `green` | the turned panorama with the area painted green |
| `turned` | the same turn, without paint |
| `turn` | the turn in pixels, for 360 Turn back |

### 360 Turn back — `ERPTurnBack`

Undoes the turn of 360 Repair area: give it the `turn` output and an image of the same width.

### 360 -> camera views + sheet — `ERPToViews`

Normal camera views taken from the centre of a panorama, turning right from one view to the next.

| Input | Default | |
|---|---|---|
| `image` | | a 2:1 panorama |
| `views` | 6 | number of views around the full turn (360 / views degrees apart) |
| `width`, `height` | 1024 × 576 | size of each view |
| `h_fov_deg` | 90 | field of view of each view; wider than 360 / views makes neighbours overlap |
| `first_yaw_deg` | 0 | direction of view 1: 0 = centre of the panorama, positive = further right |
| `margin` | 24 | white gap around and between the views on the sheet |

| Output | |
|---|---|
| `views` | batch, one image per view |
| `sheet` | the views stacked in one column on a white page |

### Load 360 Image (viewer) — `Load360Image`

Loads a 2:1 panorama and shows it as a 360 view in the node: drag to turn, wheel to zoom, double-click to reset.
The white frame in the viewer is the camera of the `image` output; turning and zooming in the viewer change
`yaw_deg`, `pitch_deg` and `h_fov_deg`, and typing a value moves the viewer.

| Input | Default | |
|---|---|---|
| `image` | | the 2:1 panorama |
| `yaw_deg` | 0 | direction of the camera: 0 = centre of the panorama, positive = further right |
| `pitch_deg` | 0 | camera tilt: positive looks up |
| `h_fov_deg` | 90 | horizontal field of view of the camera |
| `width`, `height` | 1024 × 576 | size of the photo, or of each view of the sheet |
| `sheet` | photo | **photo**: one normal camera photo, the frame of the viewer. **views sheet**: the frame is view 1, then views turning right around the full turn, stacked in one column on a white page. The number of views follows `h_fov_deg` so neighbours share about a third (90° → 6 views, 60° → 9); the viewer shows it at the bottom left |

| Output | |
|---|---|
| `panorama` | the loaded panorama |
| `image` | the photo or the views sheet |
| `frame_mask` | the area of the panorama seen by the frame, at the size of the panorama |

## Workflows

In `workflows/`. Open one, load your image, fill the fields whose title starts with **EDIT ME**, and run.

| Workflow | What it does |
|---|---|
| `photo_to_pano360_klein` | photo → 360 panorama with FLUX.2 Klein 9B, two passes (the second regenerates the area behind the camera and the seam). Fast |
| `photo_to_pano360_krea2` | same with Krea 2; keeps the pixels of the photo |
| `pano360_seam_fix_klein` | repairs the left/right seam of any 2:1 panorama with Klein, or any area framed in the 360 viewer; the rest of the image is kept |
| `pano360_seam_fix_krea2` | same with Krea 2 |
| `pano360_to_views_sheet` | panorama → one camera photo framed in the viewer, or a single-column sheet of views |

`workflows/experimental/` holds workflows whose results are less reliable: Qwen-Image 2.1, MiniMax H3 image and
P-H3 image (the last two end with the Klein seam repair).

Each workflow saves its result in `ComfyUI/output/`; the two-pass photo → panorama image workflows also save the
first pass.

## Writing the prompts

`skills/pano360-prompting` is a guide, written as a Claude Code skill but readable as plain text, on how to fill the
EDIT ME fields of the photo → panorama workflows (Scene, Style only, Back).
