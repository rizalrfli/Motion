r"""
One-Command Unified Production Orchestrator (V1 Editorial + V2/V3 RC Investigative)
Usage:
  python C:\Motion\tools\scripts\run_pipeline.py --config project.json --out C:\Motion\out\video.mp4
  python C:\Motion\tools\scripts\run_pipeline.py --config project.json --preview-only --work-dir ./preview_out
"""
import os
import sys
import json
import time
import argparse
import subprocess
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent


def run_step(label: str, cmd: list):
    print(f"\n================ {label} ================", flush=True)
    t0 = time.time()
    res = subprocess.run(cmd)
    if res.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {res.returncode}")
    print(f"DONE {label} in {time.time() - t0:.1f}s", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Unified Editorial & Investigative Motion Pipeline")
    parser.add_argument("--config", required=True, help="Path to project.json")
    parser.add_argument("--out", default=None, help="Final output MP4 path (required unless --preview-only)")
    parser.add_argument("--work-dir", default=None, help="Intermediate staging folder")
    parser.add_argument("--workers", type=int, default=6, help="Parallel Chrome CDP workers")
    parser.add_argument("--stride", type=int, default=2, help="AI matting keyframe stride for replace_bg segments")
    parser.add_argument("--crf", type=int, default=20, help="H.264 CRF quality")
    parser.add_argument("--preview-only", action="store_true", help="Only capture midpoint preview PNGs of every scene & transition")
    args = parser.parse_args()

    cfg_path = Path(args.config).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    work_dir = Path(args.work_dir).resolve() if args.work_dir else (cfg_path.parent / f"_work_{cfg_path.stem}")
    work_dir.mkdir(parents=True, exist_ok=True)

    if args.preview_only:
        prev_dir = work_dir / "previews"
        run_step("MOTION PREVIEWS", [
            "node", str(SCRIPTS_DIR / "render_motion.mjs"),
            "--config", str(cfg_path),
            "--out-dir", str(prev_dir),
            "--preview-only"
        ])
        print(f"\nPreviews saved in: {prev_dir}")
        return

    if not args.out:
        raise SystemExit("Please specify --out <output.mp4> (or use --preview-only)")

    aroll_dir = work_dir / "aroll_clips"
    motion_dir = work_dir / "motion_frames"
    audio_wav = work_dir / "master_audio.wav"

    # 1. A-Roll / Archive segments (skip cleanly if none configured)
    if cfg.get("aroll_segments"):
        run_step("STAGE 1: A-ROLL & CAMERA PAN", [
            sys.executable, str(SCRIPTS_DIR / "build_aroll.py"),
            "--config", str(cfg_path),
            "--out-dir", str(aroll_dir),
            "--stride", str(args.stride)
        ])

    # 2. Motion Graphics RGBA frame sequence via Headless Chrome CDP
    run_step("STAGE 2: MOTION GRAPHICS (CHROME CDP)", [
        "node", str(SCRIPTS_DIR / "render_motion.mjs"),
        "--config", str(cfg_path),
        "--out-dir", str(motion_dir),
        "--workers", str(args.workers)
    ])

    # 3. Audio Mastering (Vocal cleanup + BGM + Tactile SFX + LUFS)
    run_step("STAGE 3: STUDIO AUDIO & SFX", [
        sys.executable, str(SCRIPTS_DIR / "build_audio.py"),
        "--config", str(cfg_path),
        "--out-wav", str(audio_wav)
    ])

    # 4. Final Compositing & Atomic Export
    run_step("STAGE 4: FINAL COMPOSITING", [
        sys.executable, str(SCRIPTS_DIR / "compose_final.py"),
        "--config", str(cfg_path),
        "--aroll-dir", str(aroll_dir),
        "--motion-dir", str(motion_dir),
        "--audio-wav", str(audio_wav),
        "--out-mp4", str(Path(args.out).resolve()),
        "--crf", str(args.crf)
    ])

    # 5. Strict Bitstream Verification
    run_step("STAGE 5: BITSTREAM INTEGRITY CHECK", [
        "ffmpeg", "-v", "error", "-i", str(Path(args.out).resolve()), "-f", "null", "-"
    ])
    print(f"\nALL STAGES VERIFIED (0 DECODE ERRORS) -> {args.out}")


if __name__ == "__main__":
    main()
