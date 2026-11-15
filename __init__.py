"""Helpers for 360 equirectangular (ERP) outpainting with the Krea 2 360 outpaint LoRA.

The LoRA was trained on photos PROJECTED onto the 2:1 canvas at their real field of view
(pinhole -> equirect, straight lines curve), not pasted flat. A flat paste makes it invent
a wrong geometry and repeat the furniture.
"""
import math

import torch
import torch.nn.functional as F

from nodes import LoadImage

WEB_DIRECTORY = "./web"

GREEN = (0.0, 1.0, 0.0)  # the LoRA's "fill me" colour, pure #00FF00


class PerspToERPCanvas:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "width": ("INT", {"default": 1440, "min": 64, "max": 8192, "step": 16}),
            "height": ("INT", {"default": 720, "min": 32, "max": 4096, "step": 16}),
            "h_fov_deg": ("FLOAT", {"default": 90.0, "min": 20.0, "max": 170.0, "step": 1.0,
                                    "tooltip": "Horizontal field of view of the photo. Phone ~70, wide interior shot ~90, ultra-wide ~110. Bigger = the photo takes more of the panorama."}),
            "pitch_deg": ("FLOAT", {"default": 0.0, "min": -90.0, "max": 90.0, "step": 1.0,
                                    "tooltip": "Camera tilt: positive if the photo looks up, negative if it looks down."}),
        }}

    RETURN_TYPES = ("IMAGE", "MASK")
    RETURN_NAMES = ("canvas", "photo_mask")
    FUNCTION = "build"
    CATEGORY = "image/360"

    def build(self, image, width, height, h_fov_deg, pitch_deg):
        W, H = int(width), int(height)
        src = image[:1, :, :, :3].movedim(-1, 1).float().cpu()
        sh, sw = src.shape[2:]
        f = (sw / 2.0) / math.tan(math.radians(h_fov_deg) / 2.0)
        cx, cy = (sw - 1) / 2.0, (sh - 1) / 2.0
        lon = (torch.arange(W, dtype=torch.float32) + 0.5) / W * 2 * math.pi - math.pi
        lat = math.pi / 2 - (torch.arange(H, dtype=torch.float32) + 0.5) / H * math.pi
        lat_g, lon_g = torch.meshgrid(lat, lon, indexing="ij")
        cl = torch.cos(lat_g)
        dx, dy, dz = cl * torch.sin(lon_g), torch.sin(lat_g), cl * torch.cos(lon_g)
        ap = math.radians(pitch_deg)
        if ap:
            dy, dz = math.cos(ap) * dy - math.sin(ap) * dz, math.sin(ap) * dy + math.cos(ap) * dz
        front = dz > 1e-6
        dzc = torch.where(front, dz, torch.ones_like(dz))
        xf, yf = f * dx / dzc + cx, cy - f * dy / dzc
        valid = front & (xf >= 0) & (xf <= sw - 1) & (yf >= 0) & (yf <= sh - 1)
        grid = torch.stack([2 * xf / max(sw - 1, 1) - 1, 2 * yf / max(sh - 1, 1) - 1], dim=-1).unsqueeze(0)
        # the photo is minified a lot on the canvas: area-prefilter to ~2x its footprint, or the bicubic warp aliases
        tw = int(round(W * h_fov_deg / 360.0 * 2.0))
        if tw < sw:
            src = F.interpolate(src, size=(max(1, round(tw * sh / sw)), tw), mode="area")
        warped = F.grid_sample(src, grid, mode="bicubic", padding_mode="border", align_corners=True)[0].clamp(0, 1)
        a = valid.float().unsqueeze(0)
        canvas = warped * a + torch.tensor(GREEN).view(3, 1, 1) * (1 - a)
        return (canvas.movedim(0, -1).unsqueeze(0), valid.float().unsqueeze(0))


class ERPRoll:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "green_band": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 0.9, "step": 0.01,
                                     "tooltip": "After the 180 degree turn, paint this fraction of the width green in the middle (= what was behind the camera) so the LoRA regenerates it. 0 = just turn."}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "roll"
    CATEGORY = "image/360"
    DESCRIPTION = "Turn a 360 panorama by 180 degrees (left/right seam goes to the middle). Applying it twice gives the original back."

    def roll(self, image, green_band):
        W = image.shape[2]
        out = torch.roll(image[..., :3], W // 2, dims=2).clone()
        if green_band > 0:
            x0 = round(W * (0.5 - green_band / 2) / 16) * 16
            x1 = round(W * (0.5 + green_band / 2) / 16) * 16
            out[:, :, x0:x1, :] = torch.tensor(GREEN, dtype=out.dtype, device=out.device)
        return (out,)


class ERPRepairArea:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "frame": ("BOOLEAN", {"default": False, "label_on": "viewer frame", "label_off": "left/right seam",
                                  "tooltip": "left/right seam: turn by 180 degrees and paint a band in the middle. "
                                             "viewer frame: turn so the frame_mask is in the middle and paint it."}),
            "seam_band": ("FLOAT", {"default": 0.34, "min": 0.02, "max": 0.9, "step": 0.01,
                                    "tooltip": "Width (fraction of the image) of the green band over the left/right seam."}),
            "frame_grow": ("INT", {"default": 24, "min": 0, "max": 512, "step": 8,
                                   "tooltip": "viewer frame: paint this many pixels green around the frame too. The soft edge of the paste then falls "
                                              "outside the frame, so nothing of the old content shows through inside it."}),
        }, "optional": {
            "frame_mask": ("MASK", {"tooltip": "frame_mask of Load 360 Image: the area seen by the frame of its viewer."}),
        }}

    RETURN_TYPES = ("IMAGE", "IMAGE", "INT")
    RETURN_NAMES = ("green", "turned", "turn")
    FUNCTION = "prepare"
    CATEGORY = "image/360"
    DESCRIPTION = ("Turn a 360 panorama so the area to repair is in the middle, away from the left/right edges, and paint it green for a 360 "
                   "outpaint LoRA. green: with the area painted; turned: the same turn without paint; turn: give it to 360 Turn back.")

    def prepare(self, image, frame, seam_band, frame_grow=24, frame_mask=None):
        H, W = image.shape[1:3]
        img = image[..., :3]
        if not frame:
            turn = W // 2
            area = torch.zeros(H, W, dtype=torch.bool)
            x0, x1 = round(W * (0.5 - seam_band / 2) / 16) * 16, round(W * (0.5 + seam_band / 2) / 16) * 16
            area[:, x0:x1] = True
        else:
            if frame_mask is None:
                raise ValueError("viewer frame: connect the frame_mask output of Load 360 Image")
            # the frame mask comes at the size of the loaded panorama, the image may be the work size
            m = F.interpolate(frame_mask[:1, None].float().cpu(), size=(H, W), mode="bilinear") > 0.5
            if not m.any():
                raise ValueError("the viewer frame covers nothing")
            if frame_grow > 0:
                # wrap left/right before dilating, so an area across the seam grows on both sides
                k = int(frame_grow)
                padded = F.pad(m.float(), (k, k, 0, 0), mode="circular")
                m = F.max_pool2d(padded, 2 * k + 1, stride=1, padding=(k, 0))[..., :, :] > 0.5
            m = m[0, 0]
            # circular mean of the columns: an area across the left/right edges is still found in one piece
            cols = m.sum(0).float()
            a = (torch.arange(W, dtype=torch.float32) + 0.5) / W * 2 * math.pi
            centre = math.atan2(float((cols * a.sin()).sum()), float((cols * a.cos()).sum())) % (2 * math.pi)
            turn = int(round(W / 2 - (centre / (2 * math.pi) * W - 0.5))) % W
            area = torch.roll(m, turn, dims=1)
        turned = torch.roll(img, turn, dims=2)
        green = turned.clone()
        green[:, area.to(green.device)] = torch.tensor(GREEN, dtype=green.dtype, device=green.device)
        return (green, turned, turn)


class ERPTurnBack:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "turn": ("INT", {"default": 0, "min": 0, "max": 65536, "tooltip": "turn output of 360 Repair area."}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "back"
    CATEGORY = "image/360"
    DESCRIPTION = "Undo the turn of 360 Repair area. The image must have the same width as the one that was turned."

    def back(self, image, turn):
        return (torch.roll(image, -int(turn), dims=2),)


def view_rays(W, H, h_fov_deg, pitch_deg):
    """Longitude (relative to the camera's yaw) and latitude seen by each pixel of a normal camera view."""
    f = (W / 2.0) / math.tan(math.radians(h_fov_deg) / 2.0)
    x = torch.arange(W, dtype=torch.float32) + 0.5 - W / 2.0
    y = H / 2.0 - (torch.arange(H, dtype=torch.float32) + 0.5)
    y_g, x_g = torch.meshgrid(y, x, indexing="ij")
    z_g = torch.full_like(x_g, f)
    ap = math.radians(pitch_deg)
    if ap:
        y_g, z_g = math.cos(ap) * y_g + math.sin(ap) * z_g, math.cos(ap) * z_g - math.sin(ap) * y_g
    return torch.atan2(x_g, z_g), torch.atan2(y_g, torch.sqrt(x_g * x_g + z_g * z_g))


def sample_erp(src, lon, lat):
    ph, pw = src.shape[2:]
    # the panorama wraps left/right: pad it so the view that straddles the seam samples across it
    src = F.pad(src, (2, 2, 0, 0), mode="circular")
    u = (lon / (2 * math.pi) + 0.5) % 1.0 * pw - 0.5
    gy = 2 * ((math.pi / 2 - lat) / math.pi * ph - 0.5) / max(ph - 1, 1) - 1
    grid = torch.stack([2 * (u + 2) / (pw + 3) - 1, gy], dim=-1).unsqueeze(0)
    return F.grid_sample(src, grid, mode="bicubic", padding_mode="border", align_corners=True)[0].clamp(0, 1).movedim(0, -1)


def frame_mask_erp(PW, PH, yaw_deg, pitch_deg, h_fov_deg, W, H):
    """Pixels of a PW x PH panorama seen by a W x H camera view: the inverse of view_rays + sample_erp."""
    lon = (torch.arange(PW, dtype=torch.float32) + 0.5) / PW * 2 * math.pi - math.pi - math.radians(yaw_deg)
    lat = math.pi / 2 - (torch.arange(PH, dtype=torch.float32) + 0.5) / PH * math.pi
    lat_g, lon_g = torch.meshgrid(lat, lon, indexing="ij")
    cl = torch.cos(lat_g)
    x, y, z = cl * torch.sin(lon_g), torch.sin(lat_g), cl * torch.cos(lon_g)
    ap = math.radians(pitch_deg)
    y, z = math.cos(ap) * y - math.sin(ap) * z, math.sin(ap) * y + math.cos(ap) * z
    f = (W / 2.0) / math.tan(math.radians(h_fov_deg) / 2.0)
    zc = torch.where(z > 1e-6, z, torch.ones_like(z))
    inside = (z > 1e-6) & ((f * x / zc).abs() <= W / 2.0) & ((f * y / zc).abs() <= H / 2.0)
    return inside.float().unsqueeze(0)


def views_sheet(views, margin):
    """Views stacked top to bottom on one white sheet."""
    H, W = views[0].shape[:2]
    # one column, not a grid: side by side, the video model stitches neighbouring views into one wide shot
    sheet = torch.ones(len(views) * H + (len(views) + 1) * margin, W + 2 * margin, 3)
    for i, view in enumerate(views):
        top = margin + i * (H + margin)
        sheet[top:top + H, margin:margin + W] = view
    return sheet


def views_for_fov(h_fov_deg):
    """Fewest views around the full turn so that neighbours share about a third of their width (90 deg -> 6 views)."""
    return max(2, math.ceil(360.0 / (h_fov_deg * 2.0 / 3.0) - 1e-6))


class ERPToViews:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "views": ("INT", {"default": 6, "min": 2, "max": 16,
                              "tooltip": "Number of views around the full turn. Each one is turned 360 / views degrees to the right of the previous one."}),
            "width": ("INT", {"default": 1024, "min": 64, "max": 4096, "step": 16}),
            "height": ("INT", {"default": 576, "min": 64, "max": 4096, "step": 16}),
            "h_fov_deg": ("FLOAT", {"default": 90.0, "min": 20.0, "max": 150.0, "step": 1.0,
                                    "tooltip": "Horizontal field of view of each view. Wider than 360 / views makes neighbours overlap: 6 views at 90 share 30 degrees on each side."}),
            "first_yaw_deg": ("FLOAT", {"default": 0.0, "min": -180.0, "max": 180.0, "step": 1.0,
                                        "tooltip": "Direction of view 1. 0 = the centre of the panorama, positive = further right."}),
            "margin": ("INT", {"default": 24, "min": 0, "max": 256,
                               "tooltip": "White gap around and between the views on the sheet."}),
        }}

    RETURN_TYPES = ("IMAGE", "IMAGE")
    RETURN_NAMES = ("views", "sheet")
    FUNCTION = "split"
    CATEGORY = "image/360"
    DESCRIPTION = "Normal camera views of a 360 panorama, turning right from one to the next: as a batch, and stacked top to bottom on one white sheet."

    def split(self, image, views, width, height, h_fov_deg, first_yaw_deg, margin):
        W, H = int(width), int(height)
        src = image[:1, :, :, :3].movedim(-1, 1).float().cpu()
        lon, lat = view_rays(W, H, h_fov_deg, 0.0)
        out = [sample_erp(src, lon + math.radians(first_yaw_deg + 360.0 * i / views), lat) for i in range(views)]
        return (torch.stack(out), views_sheet(out, margin).unsqueeze(0))


class Load360Image:
    @classmethod
    def INPUT_TYPES(cls):
        # no "image_upload" flag: it would add the flat preview, and web/pano360_viewer.js draws the 360 one
        # yaw / pitch / fov are also driven by dragging and zooming in the viewer
        return {"required": {
            "image": (LoadImage.INPUT_TYPES()["required"]["image"][0],),
            "yaw_deg": ("FLOAT", {"default": 0.0, "min": -180.0, "max": 180.0, "step": 1.0,
                                  "tooltip": "Direction of the photo. 0 = the centre of the panorama, positive = further right."}),
            "pitch_deg": ("FLOAT", {"default": 0.0, "min": -90.0, "max": 90.0, "step": 1.0,
                                    "tooltip": "Camera tilt of the photo: positive looks up, negative looks down."}),
            "h_fov_deg": ("FLOAT", {"default": 90.0, "min": 20.0, "max": 150.0, "step": 1.0,
                                    "tooltip": "Horizontal field of view of the photo."}),
            "width": ("INT", {"default": 1024, "min": 64, "max": 4096, "step": 16}),
            "height": ("INT", {"default": 576, "min": 64, "max": 4096, "step": 16}),
            # last, so workflows saved before it keep their widget values
            "sheet": ("BOOLEAN", {"default": False, "label_on": "views sheet", "label_off": "photo",
                                  "tooltip": "photo: the frame of the viewer. views sheet: views of that frame turning right around the full turn, "
                                             "stacked on one white sheet. The number of views follows the field of view so neighbours share about a third."}),
        }}

    RETURN_TYPES = ("IMAGE", "IMAGE", "MASK")
    RETURN_NAMES = ("panorama", "image", "frame_mask")
    FUNCTION = "load"
    CATEGORY = "image/360"
    DESCRIPTION = "Load a 2:1 equirectangular panorama and look around in it: drag to turn, wheel to zoom. The frame in the viewer is the normal camera photo sent to the image output, or the first view of the sheet."
    VALIDATE_INPUTS = LoadImage.VALIDATE_INPUTS

    @classmethod
    def IS_CHANGED(cls, image, **kwargs):
        return LoadImage.IS_CHANGED(image)

    def load(self, image, yaw_deg, pitch_deg, h_fov_deg, width, height, sheet=False):
        pano = LoadImage().load_image(image)[0]
        src = pano[:1, :, :, :3].movedim(-1, 1).float().cpu()
        lon, lat = view_rays(int(width), int(height), h_fov_deg, pitch_deg)
        mask = frame_mask_erp(src.shape[3], src.shape[2], yaw_deg, pitch_deg, h_fov_deg, int(width), int(height))
        if not sheet:
            return (pano, sample_erp(src, lon + math.radians(yaw_deg), lat).unsqueeze(0), mask)
        n = views_for_fov(h_fov_deg)
        views = [sample_erp(src, lon + math.radians(yaw_deg + 360.0 * i / n), lat) for i in range(n)]
        return (pano, views_sheet(views, 24).unsqueeze(0), mask)


NODE_CLASS_MAPPINGS = {"PerspToERPCanvas": PerspToERPCanvas, "ERPRoll": ERPRoll, "ERPToViews": ERPToViews, "Load360Image": Load360Image,
                       "ERPRepairArea": ERPRepairArea, "ERPTurnBack": ERPTurnBack}
NODE_DISPLAY_NAME_MAPPINGS = {"PerspToERPCanvas": "Photo -> 360 canvas (perspective warp)", "ERPRoll": "360 Roll 180 (+ green back band)", "ERPToViews": "360 -> camera views + sheet", "Load360Image": "Load 360 Image (viewer)",
                              "ERPRepairArea": "360 Repair area: turn to the middle + green", "ERPTurnBack": "360 Turn back"}
