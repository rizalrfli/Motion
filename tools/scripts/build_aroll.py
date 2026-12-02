r"""
Studio A-Roll & Archive Video Processor v2.0 (V1 + V2/V3 RC Investigative)
- Config-driven via project.json (supports both 9:16 vertical and 16:9 widescreen!)
- AI portrait background replacement (rembg u2net_human_seg + anti-halo edge decontamination)
  OR direct moody studio color-grading mode (`replace_bg: false` for real studio footage)
- Dynamic Horizontal Camera Pan (`pan_x0 -> pan_x1`) for V2/V3 split-screen kinetic text,
  tier diagrams, and side-card transitions (smooth ease-in-out glide with background parallax!)
- High-Contrast B&W Noir dramatic shift mode + external Archive Clip punch-in support
"""
import os
import json
import time
import argparse
import subprocess
import cv2
import numpy as np
from PIL import Image


def ease_in_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2


def load_bg_fitted(bg_path: str, W: int, H: int) -> np.ndarray:
    bg_bgr = cv2.imread(bg_path)
    if bg_bgr is None:
        raise FileNotFoundError(f"Background image not found: {bg_path}")
    # Oversize 1.25x so horizontal camera pan & parallax zoom never hit edges
    pad = 1.28
    bh, bw = bg_bgr.shape[:2]
    scale = max((W * pad) / bw, (H * pad) / bh)
    nw, nh = int(round(bw * scale)), int(round(bh * scale))
    return cv2.resize(bg_bgr, (nw, nh), interpolation=cv2.INTER_LANCZOS4)


def crop_canvas(img: np.ndarray, W: int, H: int, zoom: float = 1.0, pan_x: float = 0.0,
                anchor_bottom: bool = False) -> np.ndarray:
    """
    Fit/crop an image to (W, H) with zoom and normalized horizontal pan_x.
    pan_x > 0 shifts subject RIGHT on screen; pan_x < 0 shifts subject LEFT on screen!
    """
    ih, iw = img.shape[:2]
    # Add margin when panning so edge stays covered (clamped safely)
    base_scale = max(W / iw, H / ih) * zoom
    nw, nh = max(W, int(round(iw * base_scale))), max(H, int(round(ih * base_scale)))
    res = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LANCZOS4)

    # Shifting crop window left moves subject RIGHT (and vice versa)
    shift_px = int(round(-pan_x * W))
    cx = (nw - W) // 2 + shift_px
    # If pan extends beyond resized image edge, reflect/pad darkly into canvas cleanly
    if cx < 0 or cx + W > nw:
        canvas = np.zeros((H, W, res.shape[2]) if res.ndim == 3 else (H, W), dtype=res.dtype)
        cy = (nh - H) if anchor_bottom else (nh - H) // 2
        cy = max(0, min(nh - H, cy))
        src_x0 = max(0, cx)
        src_x1 = min(nw, cx + W)
        dst_x0 = max(0, -cx)
        dst_x1 = dst_x0 + (src_x1 - src_x0)
        if src_x1 > src_x0:
            canvas[:, dst_x0:dst_x1] = res[cy:cy + H, src_x0:src_x1]
        return canvas

    cy = (nh - H) if anchor_bottom else (nh - H) // 2
    cy = max(0, min(nh - H, cy))
    return res[cy:cy + H, cx:cx + W]


class SpatialMaps:
    def __init__(self, W: int, H: int):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.x_norm = (xx / W) * 2.0 - 1.0
        self.y_norm = yy / H
        dist_vig = np.sqrt(((xx - W * 0.5) / (W * 0.68)) ** 2 + ((yy - H * 0.45) / (H * 0.66)) ** 2)
        self.vignette = (1.0 - 0.34 * np.clip(dist_vig - 0.42, 0, 1.2) ** 1.55)[..., None]
        self.lower_scrim = (1.0 - 0.58 * np.clip((self.y_norm - 0.62) / 0.38, 0, 1) ** 1.25)[..., None]
        self.dir_light = (0.86 + 0.22 * (0.5 * (self.x_norm + 1.0)))[..., None]
        self.right_mask = np.clip((self.x_norm + 0.15) / 1.15, 0, 1)[..., None]
        self.amber_bgr = np.array([0.10, 0.34, 0.62], dtype=np.float32)[None, None, :]


def grade_frame(fg_bgr: np.ndarray, maps: SpatialMaps, mask_u8=None, bg_bgr=None,
                mode: str = "warm", frame_idx: int = 0, scrim: bool = True) -> np.ndarray:
    H, W = fg_bgr.shape[:2]

    if mask_u8 is not None and bg_bgr is not None:
        # AI background replacement with anti-halo edge decontamination
        m_f = mask_u8.astype(np.float32) / 255.0
        m_tight = np.clip((m_f - 0.30) / 0.60, 0.0, 1.0)
        k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        m_u8 = cv2.erode((m_tight * 255.0).astype(np.uint8), k5, iterations=1)
        alpha = (cv2.GaussianBlur(m_u8, (7, 7), 1.4).astype(np.float32) / 255.0)[..., None]

        fg_f = fg_bgr.astype(np.float32) / 255.0
        fg_dark_edge = cv2.erode(fg_f, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
        m_inner = cv2.erode(m_u8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)), iterations=1)
        m_inner_f = (cv2.GaussianBlur(m_inner, (9, 9), 2.2).astype(np.float32) / 255.0)[..., None]
        edge_band = np.clip(alpha - m_inner_f, 0.0, 1.0)
        fg_decontam = fg_f * (1.0 - edge_band * 0.92) + np.minimum(fg_f, fg_dark_edge * 0.96) * (edge_band * 0.92)

        fg_g = np.power(np.clip(fg_decontam, 1e-5, 1.0), 1.12)
        fg_g[..., 2] = np.clip(fg_g[..., 2] * 0.98, 0, 1)
        fg_g[..., 1] = np.clip(fg_g[..., 1] * 0.90, 0, 1)
        fg_g[..., 0] = np.clip(fg_g[..., 0] * 0.78, 0, 1)
        fg_g = np.clip(fg_g * maps.dir_light, 0, 1)

        bg_f = (bg_bgr.astype(np.float32) / 255.0) * 0.90
        bg_blur = cv2.GaussianBlur(bg_f, (35, 35), 12)
        wrap = np.clip(edge_band * 1.35, 0.0, 0.55)
        rim_warm = np.clip(edge_band * 1.1, 0.0, 0.45) * maps.right_mask * maps.amber_bgr * 0.32
        fg_lit = np.clip(fg_g * (1.0 - wrap * 0.35) + bg_blur * (wrap * 0.35) + rim_warm, 0, 1)
        comp = fg_lit * alpha + bg_f * (1.0 - alpha)
    else:
        # Direct footage grading (already studio-shot OR external archive clip)
        comp = fg_bgr.astype(np.float32) / 255.0
        if mode in ("warm", "noir"):
            comp = np.power(np.clip(comp, 1e-5, 1.0), 1.08)
            comp[..., 2] = np.clip(comp[..., 2] * 1.02, 0, 1)
            comp[..., 1] = np.clip(comp[..., 1] * 0.96, 0, 1)
            comp[..., 0] = np.clip(comp[..., 0] * 0.88, 0, 1)

    if scrim and mode != "archive":
        comp = comp * maps.lower_scrim
    comp = comp * maps.vignette

    if mode == "noir":
        gray = 0.10 * comp[..., 0] + 0.56 * comp[..., 1] + 0.34 * comp[..., 2]
        gray = np.clip((gray - 0.06) * 1.52, 0.0, 1.0)
        gray = np.power(gray, 1.18)
        comp = np.stack([gray, gray, gray], axis=-1)

    rng = np.random.default_rng(1000 + frame_idx)
    grain = rng.normal(0.0, 0.010, (H, W, 1)).astype(np.float32)
    comp = np.clip(comp + grain, 0, 1)
    return (comp * 255.0).astype(np.uint8)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, help="Path to project.json")
    parser.add_argument("--out-dir", required=True, help="Output folder for processed A-roll/archive MP4 clips")
    parser.add_argument("--stride", type=int, default=2, help="AI matting keyframe stride when replace_bg=true")
    args = parser.parse_args()

    cfg = json.loads(open(args.config, "r", encoding="utf-8").read())
    cfg_dir = os.path.dirname(os.path.abspath(args.config))
    W = int(cfg.get("width", 1280))
    H = int(cfg.get("height", 720))
    FPS = int(cfg.get("fps", 30))
    segments = cfg.get("aroll_segments", [])

    os.makedirs(args.out_dir, exist_ok=True)
    maps = SpatialMaps(W, H)

    # Lazy-load rembg only if at least one segment requests AI background replacement
    need_rembg = any(seg.get("replace_bg", False) for seg in segments)
    sess = None
    if need_rembg:
        from rembg import new_session, remove
        sess = new_session("u2net_human_seg")

    bg_cache = {}
    t_all = time.time()

    for seg in segments:
        t0 = time.time()
        name = seg["name"]
        src_path = seg.get("video") or cfg.get("source_video")
        if src_path and not os.path.isabs(src_path):
            src_path = os.path.join(cfg_dir, src_path)
        s_sec = float(seg["start"])
        e_sec = float(seg["end"])
        src_offset = float(seg.get("source_start", s_sec))
        mode = seg.get("mode", "warm")  # 'warm' | 'noir' | 'archive'
        replace_bg = bool(seg.get("replace_bg", False))
        zoom0 = float(seg.get("zoom0", 1.0))
        zoom1 = float(seg.get("zoom1", zoom0))
        pan_x0 = float(seg.get("pan_x0", 0.0))  # V2/V3 horizontal camera pan!
        pan_x1 = float(seg.get("pan_x1", pan_x0))
        anchor_bottom = bool(seg.get("anchor_bottom", H > W))
        reframe_zoom = float(seg.get("reframe_zoom", 1.18 if (replace_bg and H > W) else 1.0))

        n_frames = int(round((e_sec - s_sec) * FPS))
        print(f"=== Segment {name} ({s_sec:.2f}-{e_sec:.2f}s, {n_frames}f, mode={mode}, pan={pan_x0:.2f}->{pan_x1:.2f}) ===", flush=True)

        bg_base = None
        if replace_bg:
            bg_path = seg.get("bg") or cfg.get("studio_bg")
            if not os.path.isabs(bg_path):
                bg_path = os.path.join(cfg_dir, bg_path)
            if bg_path not in bg_cache:
                bg_cache[bg_path] = load_bg_fitted(bg_path, W, H)
            bg_base = bg_cache[bg_path]

        cap = cv2.VideoCapture(src_path)
        src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_src = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        raw_frames = []
        for i in range(n_frames):
            src_t = src_offset + i / FPS
            src_idx = min(max(0, total_src - 1), int(round(src_t * src_fps)))
            cap.set(cv2.CAP_PROP_POS_FRAMES, src_idx)
            ret, fr = cap.read()
            if not ret:
                fr = raw_frames[-1].copy() if raw_frames else np.zeros((H, W, 3), dtype=np.uint8)
            raw_frames.append(fr)
        cap.release()

        smooth_masks = None
        if replace_bg:
            stride = int(seg.get("stride", args.stride))
            key_indices = list(range(0, n_frames, stride))
            if key_indices[-1] != n_frames - 1:
                key_indices.append(n_frames - 1)
            key_masks = {}
            for k_pos, idx in enumerate(key_indices):
                pil = Image.fromarray(cv2.cvtColor(raw_frames[idx], cv2.COLOR_BGR2RGB))
                key_masks[idx] = np.array(remove(pil, session=sess, only_mask=True), dtype=np.float32)
            interp = [None] * n_frames
            for a_i in range(len(key_indices) - 1):
                ia, ib = key_indices[a_i], key_indices[a_i + 1]
                ma, mb = key_masks[ia], key_masks[ib]
                interp[ia] = ma
                span = ib - ia
                for st in range(1, span):
                    w = st / span
                    interp[ia + st] = ma * (1.0 - w) + mb * w
            interp[key_indices[-1]] = key_masks[key_indices[-1]]
            smooth_masks = [
                np.clip(0.22 * interp[max(0, i - 1)] + 0.56 * interp[i] + 0.22 * interp[min(n_frames - 1, i + 1)], 0, 255).astype(np.uint8)
                for i in range(n_frames)
            ]

        seg_mp4 = os.path.join(args.out_dir, f"{name}.mp4")
        ff = subprocess.Popen([
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
            seg_mp4
        ], stdin=subprocess.PIPE)

        for i in range(n_frames):
            prog = i / max(1, n_frames - 1)
            ep = ease_in_out_cubic(prog)
            z = zoom0 + (zoom1 - zoom0) * prog
            px = pan_x0 + (pan_x1 - pan_x0) * ep

            fg_crop = crop_canvas(raw_frames[i], W, H, zoom=reframe_zoom * z, pan_x=px, anchor_bottom=anchor_bottom)
            m_crop = crop_canvas(smooth_masks[i], W, H, zoom=reframe_zoom * z, pan_x=px, anchor_bottom=anchor_bottom) if smooth_masks is not None else None
            # Background parallax at 50% of subject pan & zoom rate for natural 3D camera depth!
            bg_crop = crop_canvas(bg_base, W, H, zoom=1.0 + (z - 1.0) * 0.5, pan_x=px * 0.5, anchor_bottom=False) if bg_base is not None else None

            out_bgr = grade_frame(fg_crop, maps, mask_u8=m_crop, bg_bgr=bg_crop, mode=mode,
                                  frame_idx=int(s_sec * FPS) + i, scrim=seg.get("scrim", True))
            ff.stdin.write(out_bgr.tobytes())

        ff.stdin.close()
        ff.wait()
        print(f"  DONE {seg_mp4} ({time.time() - t0:.1f}s)", flush=True)

    print(f"ALL A-ROLL SEGMENTS COMPLETE in {time.time() - t_all:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
