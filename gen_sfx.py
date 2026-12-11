import wave
from pathlib import Path
import numpy as np

SFX_DIR = Path(r"E:\OffWorkRocket\sfx")
SFX_DIR.mkdir(parents=True, exist_ok=True)
SR = 44100


def save_wav(path: Path, stereo: np.ndarray):
    stereo = np.clip(stereo, -1.0, 1.0)
    pcm = (stereo * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


# 1. Crisp addictive metallic gold coin "ding-ting!" clink (0.28s)
def make_coin_clink():
    n = int(SR * 0.28)
    t = np.arange(n) / SR
    # Classic bright harmonic bell dual-tone (B5 -> E6) with metallic shimmer
    f1 = 987.77
    f2 = 1318.51
    env1 = np.exp(-t * 28.0) * (t < 0.065)
    t2 = np.maximum(0.0, t - 0.055)
    env2 = np.exp(-t2 * 15.0) * (t >= 0.055)
    s1 = (np.sin(2 * np.pi * f1 * t) + 0.35 * np.sin(2 * np.pi * f1 * 2.02 * t)) * env1
    s2 = (np.sin(2 * np.pi * f2 * t2) + 0.30 * np.sin(2 * np.pi * f2 * 2.01 * t2) + 0.14 * np.sin(2 * np.pi * f2 * 3.03 * t2)) * env2
    sig = (s1 * 0.65 + s2 * 0.85) * 0.42
    save_wav(SFX_DIR / "coin_clink.wav", np.stack([sig, sig], axis=-1))


# 2. Clean launchpad countdown tick (0.18s)
def make_countdown_beep():
    n = int(SR * 0.18)
    t = np.arange(n) / SR
    env = np.exp(-t * 22.0) * np.minimum(1.0, t / 0.004)
    sig = (np.sin(2 * np.pi * 880.0 * t) + 0.25 * np.sin(2 * np.pi * 1760.0 * t)) * env * 0.48
    save_wav(SFX_DIR / "countdown_beep.wav", np.stack([sig, sig], axis=-1))


# 3. Rocket ignition rumble + rising liftoff roar (3.4s)
def make_rocket_launch():
    dur = 3.4
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(42)
    noise = rng.standard_normal(n)
    # Multi-band low-pass rumble via simple moving averages for deep rocket thruster thrust
    rumble = np.convolve(noise, np.ones(48) / 48.0, mode="same")
    mid_roar = np.convolve(noise, np.ones(12) / 12.0, mode="same")
    # Envelope: ignite hard -> peak liftoff -> Doppler fade as rocket leaves atmosphere!
    env = np.minimum(1.0, t / 0.25) * np.exp(-np.maximum(0.0, t - 1.4) * 1.15)
    # Rising turbine whine sweep 120Hz -> 620Hz
    phase = 2 * np.pi * (110.0 * t + 115.0 * t * t)
    whine = np.sin(phase) * 0.14 * np.exp(-np.maximum(0.0, t - 1.0) * 1.3)
    L = (rumble * 1.5 + mid_roar * 0.55 + whine) * env * 0.65
    R = (np.roll(rumble, 18) * 1.5 + np.roll(mid_roar, 9) * 0.55 + whine) * env * 0.65
    save_wav(SFX_DIR / "rocket_launch.wav", np.stack([L, R], axis=-1))


# 4. Celebratory "下班啦!" champagne confetti pop + joyful sparkling arpeggio chord (1.6s)
def make_celebration():
    dur = 1.6
    n = int(SR * dur)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    # Punchy champagne cork pop at t=0.0..0.09s
    pop_noise = np.convolve(rng.standard_normal(n), np.ones(8) / 8.0, mode="same")
    pop = pop_noise * np.exp(-t * 38.0) * 0.95
    # Joyful C-major-9 sparkle bell arpeggio (C5-E5-G5-B5-D6-G6)
    notes = [(0.02, 523.25), (0.07, 659.25), (0.12, 783.99), (0.17, 987.77), (0.22, 1174.66), (0.28, 1567.98)]
    chime = np.zeros(n)
    for t0, freq in notes:
        dt = np.maximum(0.0, t - t0)
        mask = (t >= t0).astype(float)
        env = np.exp(-dt * 3.8) * np.minimum(1.0, dt / 0.005) * mask
        chime += (np.sin(2 * np.pi * freq * dt) + 0.28 * np.sin(2 * np.pi * freq * 2.0 * dt)) * env * 0.20
    sig = (pop + chime) * 0.72
    save_wav(SFX_DIR / "celebration.wav", np.stack([sig, np.roll(sig, 14)], axis=-1))


make_coin_clink()
make_countdown_beep()
make_rocket_launch()
make_celebration()
print("SFX GENERATED OK:", [p.name for p in sorted(SFX_DIR.glob("*.wav"))])
