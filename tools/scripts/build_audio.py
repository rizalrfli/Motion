r"""
Editorial & Investigative Documentary Audio Engine v2.0 (V1 + V2/V3)
- 100% config-driven via project.json (any duration, delayed BGM drop, voice ducking, LUFS target)
- Two full studio BGM moods:
    * 'felt_piano'          (V1 warm reflective emotional felt-piano + velvet pad)
    * 'investigative_tense' (V2/V3 brooding D-minor piano ostinato + sub-bass pulse + tense pad)
- 14 synced physical SFX generators covering all V1 + V2/V3 transitions & visual cues
- Studio vocal cleanup (highpass, afftdn, custom EQ notches, broadcast compression) + LUFS mastering
"""
import os
import json
import argparse
import subprocess
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

SR = 44100


def butter_filter(x, cutoff, btype='low', order=3):
    nyq = SR * 0.5
    if isinstance(cutoff, (list, tuple)):
        wn = [max(0.001, min(0.99, c / nyq)) for c in cutoff]
    else:
        wn = max(0.001, min(0.99, cutoff / nyq))
    sos = butter(order, wn, btype=btype, output='sos')
    return sosfilt(sos, x)


def simple_stereo_reverb(sig_l, sig_r, wet=0.34, decay=0.48):
    n = len(sig_l)
    out_l = sig_l.copy()
    out_r = sig_r.copy()
    taps_l = [(23, 0.42), (47, 0.34), (79, 0.27), (127, 0.22), (191, 0.17), (269, 0.13), (367, 0.095), (487, 0.065)]
    taps_r = [(29, 0.42), (53, 0.34), (89, 0.27), (139, 0.22), (211, 0.17), (293, 0.13), (389, 0.095), (509, 0.065)]
    rev_l = np.zeros(n, dtype=np.float32)
    rev_r = np.zeros(n, dtype=np.float32)
    feed_l = butter_filter(0.75 * sig_l + 0.25 * sig_r, 2600, 'low', 2)
    feed_r = butter_filter(0.25 * sig_l + 0.75 * sig_r, 2600, 'low', 2)
    for ms, g in taps_l:
        d = int(ms * SR / 1000)
        if d < n:
            rev_l[d:] += feed_l[:n - d] * (g * decay * 1.45)
    for ms, g in taps_r:
        d = int(ms * SR / 1000)
        if d < n:
            rev_r[d:] += feed_r[:n - d] * (g * decay * 1.45)
    rev_l = butter_filter(rev_l, 2200, 'low', 2)
    rev_r = butter_filter(rev_r, 2200, 'low', 2)
    for ms, g in [(113, 0.35), (257, 0.24)]:
        d = int(ms * SR / 1000)
        if d < n:
            rev_l[d:] += rev_r[:n - d] * g
            rev_r[d:] += rev_l[:n - d] * g
    return out_l * (1.0 - wet * 0.3) + rev_l * wet, out_r * (1.0 - wet * 0.3) + rev_r * wet


def midi_to_hz(m):
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def add_stereo(buf_l, buf_r, clip_l, clip_r, start_sec):
    s = int(round(start_sec * SR))
    if s >= len(buf_l):
        return
    if s < 0:
        clip_l = clip_l[-s:]
        clip_r = clip_r[-s:]
        s = 0
    e = min(len(buf_l), s + len(clip_l))
    L = e - s
    if L > 0:
        buf_l[s:e] += clip_l[:L]
        buf_r[s:e] += clip_r[:L]


def synth_felt_piano_note(midi_note, duration, velocity=0.75, dark=False, rng=None):
    if rng is None:
        rng = np.random.default_rng(midi_note)
    n = int(round(duration * SR))
    t = np.arange(n, dtype=np.float32) / SR
    f0 = midi_to_hz(midi_note)
    harmonics = [(1, 1.00, 1.0), (2, 0.38 if dark else 0.42, 1.35), (3, 0.12 if dark else 0.16, 1.9), (4, 0.045, 2.6), (5, 0.018, 3.4)]
    B = 0.00022
    base_decay = max(0.8, (2.4 if dark else 3.2) - (midi_note - 45) * 0.042)
    sig_l = np.zeros(n, dtype=np.float32)
    sig_r = np.zeros(n, dtype=np.float32)
    for k, amp, d_mul in harmonics:
        fk = f0 * k * np.sqrt(1.0 + B * k * k)
        if fk > 6000:
            continue
        env = 0.65 * np.exp(-t / (base_decay / d_mul)) + 0.35 * np.exp(-t / (base_decay * 2.0 / d_mul))
        det = 1.0 + 0.00038
        ph_l = rng.uniform(0, 2 * np.pi)
        ph_r = ph_l + rng.uniform(-0.18, 0.18)
        sig_l += (amp * env * np.sin(2 * np.pi * fk * t + ph_l)).astype(np.float32)
        sig_r += (amp * env * np.sin(2 * np.pi * fk * det * t + ph_r)).astype(np.float32)

    thump_n = min(n, int(0.032 * SR))
    thump = butter_filter(rng.normal(0, 1, thump_n).astype(np.float32), 320, 'low', 2) * np.exp(-np.arange(thump_n) / (0.009 * SR)) * 0.15
    sig_l[:thump_n] += thump
    sig_r[:thump_n] += thump

    att = min(n, int(0.014 * SR))
    sig_l[:att] *= 0.5 * (1.0 - np.cos(np.pi * np.arange(att) / att))
    sig_r[:att] *= 0.5 * (1.0 - np.cos(np.pi * np.arange(att) / att))
    rel = min(n, int(0.14 * SR))
    sig_l[-rel:] *= np.linspace(1.0, 0.0, rel)
    sig_r[-rel:] *= np.linspace(1.0, 0.0, rel)

    pan = np.clip((midi_note - 60) / 36.0, -0.45, 0.45)
    return sig_l * velocity * (0.5 - pan * 0.35) * 1.4, sig_r * velocity * (0.5 + pan * 0.35) * 1.4


def synth_warm_pad_chord(midi_notes, duration, velocity=0.22, cutoff=560):
    n = int(round(duration * SR))
    t = np.arange(n, dtype=np.float32) / SR
    l = np.zeros(n, dtype=np.float32)
    r = np.zeros(n, dtype=np.float32)
    for idx, m in enumerate(midi_notes):
        f = midi_to_hz(m)
        lfo = 1.0 + 0.0014 * np.sin(2 * np.pi * (0.28 + idx * 0.07) * t)
        w1 = np.sin(2 * np.pi * f * t * lfo) + 0.32 * np.sin(2 * np.pi * f * 2.002 * t) + 0.10 * np.sin(2 * np.pi * f * 3.001 * t)
        w2 = np.sin(2 * np.pi * f * 1.0018 * t) + 0.30 * np.sin(2 * np.pi * f * 1.998 * t) + 0.09 * np.sin(2 * np.pi * f * 2.999 * t)
        l += w1.astype(np.float32)
        r += w2.astype(np.float32)
    att = min(n // 2, int(0.85 * SR))
    rel = min(n // 2, int(0.95 * SR))
    env = np.ones(n, dtype=np.float32)
    env[:att] = 0.5 * (1.0 - np.cos(np.pi * np.arange(att) / att))
    env[-rel:] = 0.5 * (1.0 + np.cos(np.pi * np.arange(rel) / rel))
    scale = velocity / max(1, len(midi_notes))
    return butter_filter(l * env, cutoff, 'low', 3) * scale, butter_filter(r * env, cutoff, 'low', 3) * scale


def synth_sub_pulse(midi_note, duration, bpm=86, velocity=0.30):
    """Dark investigative pulsing bass bed (V2/V3 Raymond Chin documentary signature)."""
    n = int(round(duration * SR))
    t = np.arange(n, dtype=np.float32) / SR
    f = midi_to_hz(midi_note)
    pulse_hz = bpm / 60.0  # quarter-note heartbeat pulse
    pulse = 0.55 + 0.45 * (0.5 * (1.0 - np.cos(2 * np.pi * pulse_hz * t))) ** 1.4
    raw = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.0 * t)) * pulse
    att = min(n // 4, int(0.25 * SR))
    rel = min(n // 4, int(0.35 * SR))
    env = np.ones(n, dtype=np.float32)
    env[:att] = np.linspace(0, 1, att)
    env[-rel:] = np.linspace(1, 0, rel)
    s = butter_filter(raw * env, 240, 'low', 3).astype(np.float32) * velocity
    return s, s.copy()


def build_bgm(dur: float, mood: str = "felt_piano", start_sec: float = 0.0):
    n_samples = int(round(dur * SR))
    bgm_l = np.zeros(n_samples, dtype=np.float32)
    bgm_r = np.zeros(n_samples, dtype=np.float32)
    if mood == "none" or start_sec >= dur:
        return bgm_l, bgm_r

    rng = np.random.default_rng(2026)

    if mood == "investigative_tense":
        # V2/V3 RC Documentary Score: 86 BPM D-minor pulsing ostinato + brooding sub-bass + dark strings
        bpm = 86.0
        beat = 60.0 / bpm
        bar_len = 4.0 * beat
        prog_cycle = [
            # Dm (serious investigative tension)
            {"bass": 38, "pad": [50, 57, 62, 65], "ostinato": [50, 57, 62, 65, 64, 62, 57, 60]},
            # BbMaj7 (mounting stakes / consequence)
            {"bass": 34, "pad": [46, 53, 57, 62], "ostinato": [46, 53, 57, 62, 60, 57, 53, 57]},
            # Gm9 (darker investigative turn)
            {"bass": 43, "pad": [43, 50, 58, 62], "ostinato": [43, 50, 58, 62, 60, 58, 53, 57]},
            # A7sus4 -> A (unresolved suspense pulling into next bar)
            {"bass": 45, "pad": [45, 52, 57, 64], "ostinato": [45, 52, 57, 64, 61, 57, 52, 57]},
        ]
        n_bars = int(np.ceil((dur - start_sec) / bar_len)) + 1
        for bi in range(n_bars):
            bt = start_sec + bi * bar_len
            ch = prog_cycle[bi % len(prog_cycle)]
            # Deep pulsing sub-bass
            bl, br = synth_sub_pulse(ch["bass"], bar_len * 1.08, bpm=bpm, velocity=0.34)
            add_stereo(bgm_l, bgm_r, bl, br, bt)
            # Dark velvet tension pad
            pl, pr = synth_warm_pad_chord(ch["pad"], bar_len * 1.12, velocity=0.22, cutoff=480)
            add_stereo(bgm_l, bgm_r, pl, pr, bt)
            # Eighth-note muted felt-piano ostinato
            for step, m in enumerate(ch["ostinato"]):
                vel = (0.42 if step % 2 == 0 else 0.28) * (1.0 + 0.08 * (bi % 2))
                nl, nr = synth_felt_piano_note(m, beat * 1.8, velocity=vel, dark=True, rng=rng)
                add_stereo(bgm_l, bgm_r, nl, nr, bt + step * 0.5 * beat + rng.uniform(-0.008, 0.008))
            # Sparse high poignant piano accent every 2 bars
            if bi % 2 == 1:
                hi_m = ch["ostinato"][3] + 12
                hl, hr = synth_felt_piano_note(hi_m, beat * 3.2, velocity=0.34, dark=True, rng=rng)
                add_stereo(bgm_l, bgm_r, hl, hr, bt + 1.5 * beat)
        bgm_l, bgm_r = simple_stereo_reverb(bgm_l, bgm_r, wet=0.40, decay=0.55)
        bgm_l = butter_filter(bgm_l, 2600, 'low', 2)
        bgm_r = butter_filter(bgm_r, 2600, 'low', 2)
    else:
        # V1 Emotional Felt-Piano Score: 76 BPM BbMaj7 -> Fadd9 -> C -> Dm9
        beat = 60.0 / 76.0
        bar_len = 4.0 * beat
        cycle = [
            {"pad": [46, 53, 57, 62], "notes": [(0.0,46,0.74,3.4),(0.0,62,0.62,2.8),(0.5,53,0.50,2.6),(1.0,57,0.56,2.5),(1.5,65,0.64,2.6),(2.0,62,0.52,2.2),(2.5,69,0.58,2.4),(3.5,65,0.46,1.8)]},
            {"pad": [41, 53, 57, 60], "notes": [(0.0,41,0.72,3.4),(0.0,60,0.60,2.8),(0.5,53,0.48,2.5),(1.0,57,0.55,2.5),(1.5,67,0.62,2.6),(2.0,65,0.58,2.4),(3.0,64,0.52,2.0)]},
            {"pad": [48, 55, 60, 64], "notes": [(0.0,48,0.74,3.4),(0.0,64,0.60,2.8),(0.5,55,0.52,2.5),(1.0,62,0.58,2.4),(1.5,67,0.64,2.5),(2.0,60,0.52,2.3),(2.5,72,0.60,2.4),(3.5,67,0.48,1.8)]},
            {"pad": [50, 57, 60, 64], "notes": [(0.0,50,0.76,3.4),(0.0,65,0.62,2.8),(0.5,57,0.50,2.6),(1.0,60,0.55,2.4),(1.5,69,0.66,2.7),(2.0,64,0.54,2.4),(3.0,65,0.56,2.1)]},
        ]
        n_bars = int(np.ceil((dur - start_sec) / bar_len)) + 1
        for bi in range(n_bars):
            bt = start_sec + bi * bar_len
            bar = cycle[bi % len(cycle)]
            pl, pr = synth_warm_pad_chord(bar["pad"], bar_len * 1.12, velocity=0.23)
            add_stereo(bgm_l, bgm_r, pl, pr, bt)
            for bo, m, vel, nd in bar["notes"]:
                nl, nr = synth_felt_piano_note(m, nd, velocity=vel * 0.42, dark=False, rng=rng)
                add_stereo(bgm_l, bgm_r, nl, nr, bt + bo * beat + rng.uniform(-0.010, 0.012))
        bgm_l, bgm_r = simple_stereo_reverb(bgm_l, bgm_r, wet=0.38, decay=0.52)
        bgm_l = butter_filter(bgm_l, 3200, 'low', 2)
        bgm_r = butter_filter(bgm_r, 3200, 'low', 2)

    s_in = max(0, int(start_sec * SR))
    l_in = min(n_samples - s_in, int(0.40 * SR))
    bgm_l[:s_in] = 0; bgm_r[:s_in] = 0
    if l_in > 0:
        ramp = np.linspace(0, 1, l_in, dtype=np.float32)
        bgm_l[s_in:s_in + l_in] *= ramp
        bgm_r[s_in:s_in + l_in] *= ramp

    l_out = min(n_samples, int(0.90 * SR))
    if l_out > 0:
        ramp_out = np.linspace(1, 0, l_out, dtype=np.float32) ** 1.4
        bgm_l[-l_out:] *= ramp_out
        bgm_r[-l_out:] *= ramp_out

    peak = max(np.max(np.abs(bgm_l)), np.max(np.abs(bgm_r)), 1e-5)
    return bgm_l / peak * 0.55, bgm_r / peak * 0.55


def build_sfx(dur: float, cues: list):
    n_samples = int(round(dur * SR))
    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    rng = np.random.default_rng(777)

    def add_mono(sig, t_sec, gain=1.0, pan=0.0):
        gl = gain * np.sqrt(0.5 * (1.0 - pan))
        gr = gain * np.sqrt(0.5 * (1.0 + pan))
        add_stereo(sfx_l, sfx_r, sig * gl, sig * gr, t_sec)

    # --- V1 + V2/V3 SFX LIBRARY ---
    def ui_pop(freq=540, d=0.065):
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        ph = 2 * np.pi * np.cumsum(freq * np.exp(-t * 28.0) + 140) / SR
        click = butter_filter(rng.normal(0, 0.25, n).astype(np.float32), [1200, 3800], 'band', 2) * np.exp(-t / 0.005)
        return (np.sin(ph) * np.exp(-t / 0.014) * np.minimum(1.0, t / 0.002) + click).astype(np.float32)

    def sub_boom(d=0.65, f0=118, f1=38):
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        ph = 2 * np.pi * np.cumsum(f1 + (f0 - f1) * np.exp(-t * 8.5)) / SR
        sub = np.sin(ph) * np.exp(-t / 0.24) * np.minimum(1.0, t / 0.012)
        air = butter_filter(rng.normal(0, 1, n).astype(np.float32), [180, 1200], 'band', 2) * np.exp(-((t - 0.08) / 0.14) ** 2) * 0.42
        return (sub * 0.88 + air).astype(np.float32)

    def paper_unroll(d=0.44):
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        noise = rng.normal(0, 1, n).astype(np.float32)
        body = butter_filter(noise, [900, 4800], 'band', 3) + butter_filter(noise, [3200, 7500], 'band', 2) * 0.45
        mod = (0.55 + 0.45 * np.sin(2 * np.pi * 14.0 * t)) * np.sin(np.pi * t / d) ** 0.7
        return (body * mod * 0.65).astype(np.float32)

    def typewriter():
        n = int(0.032 * SR); t = np.arange(n, dtype=np.float32) / SR
        snap = butter_filter(rng.normal(0, 1, n).astype(np.float32), [1600, 5800], 'band', 2) * np.exp(-t / 0.0045)
        return (snap * 0.75 + np.sin(2 * np.pi * 240 * t) * np.exp(-t / 0.006) * 0.35).astype(np.float32)

    def paperclip():
        n = int(0.11 * SR); t = np.arange(n, dtype=np.float32) / SR
        metal = (np.sin(2*np.pi*3420*t)*0.6 + np.sin(2*np.pi*5780*t)*0.35 + np.sin(2*np.pi*8120*t)*0.2) * np.exp(-t/0.022)
        tap = butter_filter(rng.normal(0, 1, n).astype(np.float32), [2200, 6500], 'band', 2) * np.exp(-t/0.004) * 0.45
        return (metal * 0.5 + tap).astype(np.float32)

    def marker_swipe(d=0.38):
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        fib = butter_filter(rng.normal(0, 1, n).astype(np.float32), [1100, 3200], 'band', 3)
        squeak = np.sin(2 * np.pi * (1650 + 380 * t / d) * t) * 0.05
        return ((fib * 0.8 + squeak) * (np.sin(np.pi * t / d) ** 0.85)).astype(np.float32)

    def air_whoosh(d=0.48, bright=False):
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        w = butter_filter(rng.normal(0, 1, n).astype(np.float32), [380, 2600] if bright else [220, 1600], 'band', 2)
        env = np.exp(-((t - d * 0.48) / (d * 0.22)) ** 2)
        sh = np.sin(2 * np.pi * 660 * t) * env * (0.06 if bright else 0.0)
        return (w * env * 0.54 + sh).astype(np.float32)

    def soft_chime(freq=740, d=0.45):
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        return ((np.sin(2*np.pi*freq*t) + 0.35*np.sin(2*np.pi*freq*2*t)) * np.exp(-t/0.14) * np.minimum(1.0, t/0.008)).astype(np.float32)

    # --- NEW V2/V3 SFX ---
    def shutter_click():
        """Crisp twin-transient DSLR/evidence shutter snap (V2 rapid figure dossiers)."""
        n = int(0.085 * SR); t = np.arange(n, dtype=np.float32) / SR
        noise = rng.normal(0, 1, n).astype(np.float32)
        c1 = butter_filter(noise, [1800, 6800], 'band', 2) * np.exp(-t / 0.005)
        c2 = butter_filter(noise, [1400, 5400], 'band', 2) * np.exp(-np.maximum(0, t - 0.028) / 0.006) * (t >= 0.028)
        body = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.012) * 0.45
        return (c1 * 0.7 + c2 * 0.55 + body).astype(np.float32)

    def film_burn_crackle(d=0.42):
        """16mm analog film-burn flare whoosh + subtle projector crackle (V3 '<' flash)."""
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        flare = butter_filter(rng.normal(0, 1, n).astype(np.float32), [450, 3400], 'band', 2) * np.exp(-((t - d * 0.45) / (d * 0.20)) ** 2)
        crackle = (rng.uniform(0, 1, n) > 0.996).astype(np.float32) * rng.normal(0, 0.8, n).astype(np.float32)
        crackle = butter_filter(crackle, [2200, 7500], 'band', 2) * np.sin(np.pi * t / d)
        warm = np.sin(2 * np.pi * (140 + 180 * t / d) * t) * np.exp(-((t - d * 0.45) / (d * 0.22)) ** 2) * 0.25
        return (flare * 0.58 + crackle * 0.7 + warm).astype(np.float32)

    def card_glide_whoosh(d=0.38):
        """Silky mid-low horizontal glide whoosh (V2/V3 3D news tilt & camera pans)."""
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        w = butter_filter(rng.normal(0, 1, n).astype(np.float32), [160, 1300], 'band', 3)
        env = np.sin(np.pi * t / d) ** 1.35
        return (w * env * 0.62).astype(np.float32)

    def red_wipe_hit(d=0.32):
        """Snappy percussive kinetic slap + low punch (V2 red mask wipe 'TAPI TERNYATA')."""
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        slap = butter_filter(rng.normal(0, 1, n).astype(np.float32), [700, 3400], 'band', 2) * np.exp(-t / 0.022) * 0.72
        punch = np.sin(2 * np.pi * np.cumsum(48 + 130 * np.exp(-t * 24)) / SR) * np.exp(-t / 0.095) * 0.85
        return (slap + punch).astype(np.float32)

    def tier_drop_thud(d=0.50):
        """Weighted drop thud + dark descending warning tone (V3 Standalone tier drop)."""
        n = int(d * SR); t = np.arange(n, dtype=np.float32) / SR
        thud = np.sin(2 * np.pi * np.cumsum(42 + 95 * np.exp(-t * 16)) / SR) * np.exp(-t / 0.14) * 0.85
        warn = np.sin(2 * np.pi * (310 - 65 * t / d) * t) * np.exp(-t / 0.18) * 0.22
        return (thud + warn).astype(np.float32)

    generators = {
        "ui_pop": lambda c: ui_pop(c.get("freq", 540)),
        "sub_boom": lambda c: sub_boom(c.get("dur", 0.65)),
        "paper_unroll": lambda c: paper_unroll(c.get("dur", 0.44)),
        "typewriter": lambda c: typewriter(),
        "paperclip": lambda c: paperclip(),
        "marker_swipe": lambda c: marker_swipe(c.get("dur", 0.38)),
        "air_whoosh": lambda c: air_whoosh(c.get("dur", 0.48), bright=False),
        "bright_whoosh": lambda c: air_whoosh(c.get("dur", 0.52), bright=True),
        "soft_chime": lambda c: soft_chime(c.get("freq", 740)),
        "shutter_click": lambda c: shutter_click(),
        "film_burn_crackle": lambda c: film_burn_crackle(c.get("dur", 0.42)),
        "card_glide_whoosh": lambda c: card_glide_whoosh(c.get("dur", 0.38)),
        "red_wipe_hit": lambda c: red_wipe_hit(c.get("dur", 0.32)),
        "tier_drop_thud": lambda c: tier_drop_thud(c.get("dur", 0.50)),
    }

    for cue in cues:
        gen = generators.get(cue.get("type"))
        if gen is None:
            continue
        add_mono(gen(cue), float(cue["t"]), gain=float(cue.get("gain", 0.28)), pan=float(cue.get("pan", 0.0)))

    return simple_stereo_reverb(sfx_l, sfx_r, wet=0.16, decay=0.30)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, help="Path to project.json")
    parser.add_argument("--out-wav", required=True)
    parser.add_argument("--video", default=None, help="Optional override for source voice video/audio")
    args = parser.parse_args()

    cfg = json.loads(open(args.config, "r", encoding="utf-8").read())
    cfg_dir = os.path.dirname(os.path.abspath(args.config))
    acfg = cfg.get("audio", {})
    dur = float(cfg.get("duration", 15.0))
    n_samples = int(round(dur * SR))

    out_dir = os.path.dirname(os.path.abspath(args.out_wav))
    os.makedirs(out_dir, exist_ok=True)

    # 1. Optional vocal track extraction & studio cleanup
    src_video = args.video or acfg.get("voice_source") or cfg.get("source_video")
    if src_video and not os.path.isabs(src_video):
        src_video = os.path.join(cfg_dir, src_video)

    has_voice = bool(src_video and os.path.exists(src_video))
    v_l = np.zeros(n_samples, dtype=np.float32)
    v_r = np.zeros(n_samples, dtype=np.float32)
    duck_curve = np.ones(n_samples, dtype=np.float32)

    if has_voice:
        clean_voice_wav = os.path.join(out_dir, "_voice_clean.wav")
        filters = [
            f"atrim=0:{dur:.3f}",
            "asetpts=PTS-STARTPTS",
            "highpass=f=90",
            "afftdn=nf=-22:tn=1",
        ]
        # Optional targeted time-window notches from config (e.g., passing motorcycle reduction)
        for notch in acfg.get("notches", []):
            filters.append(f"equalizer=f={notch['freq']}:width_type=h:w={notch.get('width',160)}:g={notch.get('gain',-8)}:enable='between(t,{notch['start']},{notch['end']})'")
        filters += [
            "equalizer=f=165:width_type=h:w=110:g=2.5",
            "equalizer=f=430:width_type=h:w=220:g=-2.2",
            "equalizer=f=3200:width_type=h:w=1600:g=2.8",
            "equalizer=f=8500:width_type=h:w=3000:g=1.4",
            "acompressor=threshold=-20dB:ratio=3.2:attack=10:release=135:makeup=4.5",
            "alimiter=limit=0.92:release=50",
            f"afade=t=out:st={max(0.0, dur - 0.35):.3f}:d=0.35"
        ]
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", src_video,
            "-vn", "-af", ",".join(filters), "-ar", str(SR), "-ac", "2", "-acodec", "pcm_s16le",
            clean_voice_wav
        ], check=True)
        _, v_raw = wavfile.read(clean_voice_wav)
        v_f = v_raw.astype(np.float32) / 32768.0
        v_f = np.pad(v_f, ((0, max(0, n_samples - len(v_f))), (0, 0)))[:n_samples]
        v_l, v_r = v_f[:, 0], v_f[:, 1]
        v_rms = np.sqrt(np.mean((0.5 * (v_l + v_r)) ** 2)) + 1e-6
        vg = 0.18 / v_rms
        v_l = np.clip(v_l * vg, -0.95, 0.95)
        v_r = np.clip(v_r * vg, -0.95, 0.95)

        env = butter_filter(np.abs(0.5 * (v_l + v_r)), 2.2, 'low', 2)
        duck_curve = 1.0 - 0.44 * np.clip(env / 0.14, 0.0, 1.0)

    # 2. Synthesize BGM & Tactile SFX
    bgm_mood = acfg.get("bgm_mood", "investigative_tense")
    bgm_start = float(acfg.get("bgm_start_sec", 0.0))
    bgm_gain = float(acfg.get("bgm_gain", 0.28 if has_voice else 0.72))
    sfx_gain = float(acfg.get("sfx_gain", 0.38 if has_voice else 0.65))
    target_lufs = float(acfg.get("target_lufs", -14.0))

    print(f"Synthesizing BGM (mood={bgm_mood}, start={bgm_start}s, dur={dur}s)...", flush=True)
    bgm_l, bgm_r = build_bgm(dur, mood=bgm_mood, start_sec=bgm_start)
    print(f"Synthesizing {len(acfg.get('sfx', []))} tactile SFX cues...", flush=True)
    sfx_l, sfx_r = build_sfx(dur, acfg.get("sfx", []))

    mix_l = np.tanh((v_l + bgm_l * bgm_gain * duck_curve + sfx_l * sfx_gain) * 1.05) * 0.92
    mix_r = np.tanh((v_r + bgm_r * bgm_gain * duck_curve + sfx_r * sfx_gain) * 1.05) * 0.92

    raw_mix_wav = os.path.join(out_dir, "_mix_premaster.wav")
    wavfile.write(raw_mix_wav, SR, (np.clip(np.stack([mix_l, mix_r], axis=-1), -1.0, 1.0) * 32767.0).astype(np.int16))

    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", raw_mix_wav,
        "-af", f"loudnorm=I={target_lufs}:TP=-1.5:LRA=5",
        "-ar", str(SR), "-ac", "2", "-acodec", "pcm_s16le",
        args.out_wav
    ], check=True)
    print(f"MASTERED AUDIO WRITTEN -> {args.out_wav} (target {target_lufs} LUFS)", flush=True)


if __name__ == "__main__":
    main()
