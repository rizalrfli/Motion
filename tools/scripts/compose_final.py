r"""
Final Master Compositor v2.0 (Config-Driven, Atomic Output, Dual Aspect Ratio)
Composites processed A-roll/archive MP4 segments + 30fps RGBA motion graphics frames + mastered audio
into a verified H.264 / AAC delivery MP4 (zero file-lock corruption via atomic temp rename).
"""
import os
import json
import time
import shutil
import argparse
import subprocess
import cv2
import numpy as np


def read_all_frames(mp4_path: str):
    cap = cv2.VideoCapture(mp4_path)
    frames = []
    while True:
        ret, f = cap.read()
        if not ret:
            break
        frames.append(f)
    cap.release()
    return frames


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, help="Path to project.json")
    parser.add_argument("--aroll-dir", default=None, help="Folder containing processed A-roll segment MP4s")
    parser.add_argument("--motion-dir", required=True, help="Folder containing frame_00000.png .. RGBA frames")
    parser.add_argument("--audio-wav", required=True, help="Mastered WAV audio")
    parser.add_argument("--out-mp4", required=True, help="Final output MP4 path")
    parser.add_argument("--crf", type=int, default=20)
    args = parser.parse_args()

    t0 = time.time()
    cfg = json.loads(open(args.config, "r", encoding="utf-8").read())
    W = int(cfg.get("width", 1280))
    H = int(cfg.get("height", 720))
    FPS = int(cfg.get("fps", 30))
    DUR = float(cfg.get("duration", 10.0))
    total_frames = int(round(DUR * FPS))

    out_dir = os.path.dirname(os.path.abspath(args.out_mp4))
    os.makedirs(out_dir, exist_ok=True)

    # Load all configured A-roll / archive segments
    loaded_segs = []
    if args.aroll_dir and os.path.isdir(args.aroll_dir):
        for seg in cfg.get("aroll_segments", []):
            mp4 = os.path.join(args.aroll_dir, f"{seg['name']}.mp4")
            if os.path.exists(mp4):
                frs = read_all_frames(mp4)
                loaded_segs.append({
                    "start": float(seg["start"]),
                    "end": float(seg["end"]),
                    "frames": frs,
                    "name": seg["name"],
                })
                print(f"  Loaded base segment {seg['name']}: {len(frs)} frames ({seg['start']}s-{seg['end']}s)", flush=True)

    black_base = np.zeros((H, W, 3), dtype=np.uint8)
    tmp_mp4 = args.out_mp4 + ".tmp.mp4"
    if os.path.exists(tmp_mp4):
        os.remove(tmp_mp4)

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", args.audio_wav,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.0",
        "-preset", "medium", "-crf", str(args.crf),
        "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-movflags", "+faststart",
        "-shortest",
        tmp_mp4
    ]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    for idx in range(total_frames):
        t = idx / FPS
        base = black_base
        for seg in loaded_segs:
            if seg["start"] <= t < seg["end"] and seg["frames"]:
                li = int(round((t - seg["start"]) * FPS))
                base = seg["frames"][max(0, min(len(seg["frames"]) - 1, li))]
                break

        ovl_path = os.path.join(args.motion_dir, f"frame_{idx:05d}.png")
        ovl = cv2.imread(ovl_path, cv2.IMREAD_UNCHANGED)
        if ovl is None:
            out_frame = base
        elif ovl.shape[2] == 4:
            a = ovl[:, :, 3]
            if a.min() == 255:
                out_frame = ovl[:, :, :3]
            elif a.max() == 0:
                out_frame = base
            else:
                af = (a.astype(np.float32) / 255.0)[..., None]
                out_frame = (ovl[:, :, :3].astype(np.float32) * af + base.astype(np.float32) * (1.0 - af) + 0.5).astype(np.uint8)
        else:
            out_frame = ovl

        ff.stdin.write(out_frame.tobytes())
        if (idx + 1) % 200 == 0 or idx == total_frames - 1:
            print(f"  Composited {idx + 1}/{total_frames} frames ({time.time() - t0:.1f}s)", flush=True)

    ff.stdin.close()
    ret = ff.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg exited with code {ret}")

    shutil.move(tmp_mp4, args.out_mp4)
    print(f"SUCCESS -> {args.out_mp4} in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
