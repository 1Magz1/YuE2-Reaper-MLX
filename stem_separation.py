"""Split a finished stereo mix into separate stems using Demucs.

No music is generated. The source file is only analysed and separated into
vocals / drums / bass / other (and optionally piano / guitar).  Stems are
saved as WAV next to the transcription/output folder and can be imported into
REAPER as individual audio tracks.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import localization
from process_control import check_cancel, run_child

# Demucs model presets: (model name, default stems, description key)
MODELS = {
    "htdemucs": ("htdemucs", 4, "vocals, drums, bass, other"),
    "htdemucs_ft": ("htdemucs_ft", 4, "vocals, drums, bass, other (fine-tuned)"),
    "htdemucs_6s": ("htdemucs_6s", 6, "vocals, drums, bass, other, piano, guitar"),
    "mdx_q": ("mdx_q", 4, "vocals, drums, bass, other (quantized, lower RAM)"),
    "mdx_extra_q": ("mdx_extra_q", 4, "vocals, drums, bass, other (extra data, quantized)"),
}

STEM_NAMES_4 = ("vocals", "drums", "bass", "other")
STEM_NAMES_6 = ("vocals", "drums", "bass", "other", "piano", "guitar")
HT_MODELS = {"htdemucs", "htdemucs_ft", "htdemucs_6s"}


def separator_environment(env, root):
    """Use the same Torch cache for both workflows, retaining existing weights."""
    result = dict(env)
    result.pop("HF_HUB_OFFLINE", None)
    default_cache = Path(result.get("HOME", str(Path.home()))) / ".cache"
    default_torch = Path(result.get("XDG_CACHE_HOME", str(default_cache))) / "torch"
    cache = Path(result.get("TORCH_HOME", str(default_torch))).expanduser().resolve()
    result["TORCH_HOME"] = str(cache)
    checkpoints = cache / "hub" / "checkpoints"
    legacy = Path(root) / "separation-cache" / "hub" / "checkpoints"
    # Older Split mix to MIDI stored weights in its private cache. Demucs
    # checkpoints are immutable hash-named files; link absent ones without
    # copying, moving or overwriting either cache. On unsupported filesystems
    # Torch can fetch missing weights normally on first use.
    if legacy.is_dir() and legacy.resolve() != checkpoints.resolve():
        for candidate in legacy.glob("*.th"):
            if not re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{8}\.th", candidate.name):
                continue
            if candidate.is_symlink() or not candidate.is_file():
                continue
            try:
                checkpoints.mkdir(parents=True, exist_ok=True)
                os.link(candidate, checkpoints / candidate.name)
            except FileExistsError:
                pass
            except OSError as error:
                print(f"Could not reuse checkpoint {candidate.name}: {error}", flush=True)
    return result


def normalize_segment(model_id: str, segment: int | None) -> int:
    # Demucs 4 accepts integral seconds. HT models use a bounded training
    # segment (7.8 s in installed htdemucs/6s); 7 is a safe common maximum.
    maximum = 7 if model_id in HT_MODELS else 30
    return min(segment if segment and segment > 0 else 7, maximum)


def available_models():
    """Return sorted list of model IDs usable on this machine."""
    return sorted(MODELS)


def default_stems_for(model_id: str) -> int:
    return MODELS[model_id][1]


def stem_names(model_id: str, n_stems: int, two_stems_target="vocals"):
    available = STEM_NAMES_6 if default_stems_for(model_id) == 6 else STEM_NAMES_4
    if n_stems == 2:
        # Old settings exposed the complement as a target; both outputs are identical.
        target = "vocals" if two_stems_target == "no_vocals" else two_stems_target
        if target not in available:
            raise ValueError(localization.t("invalid_split_target"))
        return (target, "no_" + target)
    return available


def find_demucs(env):
    exe = shutil.which("demucs", path=env.get("PATH", ""))
    if not exe:
        # Also try python -m demucs layout used by the separator installer.
        python = shutil.which("python3", path=env.get("PATH", "")) or shutil.which("python", path=env.get("PATH", ""))
        if python:
            return [python, "-m", "demucs"]
        raise RuntimeError(localization.t("separator_missing"))
    return [exe]


def separate_mix(input_path, output_dir, model_id, n_stems, two_stems_target, segment, env, folder, bridge):
    """Run Demucs on input_path, writing stems into output_dir/<model>/<stem>.

    Returns dict stem_name -> Path for the produced WAV files.
    """
    input_path = Path(input_path)
    output_dir = Path(output_dir)
    check_cancel(folder)
    localization.use_folder(folder)
    names = stem_names(model_id, n_stems, two_stems_target)
    segment = normalize_segment(model_id, segment)
    output_dir.mkdir(parents=True, exist_ok=True)

    demucs = find_demucs(env)

    bridge.write_state(folder, "running", localization.t("separating"))

    args = list(demucs)
    args += ["-n", model_id, "--out", str(output_dir), "-d", "cpu", "-j", "1"]
    args += ["--segment", str(segment)]
    if n_stems == 2:
        args += ["--two-stems", names[0]]
    args += [str(input_path)]

    log_path = folder / "separation.log"
    # Standalone separation historically has no fixed execution timeout.
    run_child(args, folder, env, log_path, cwd=str(output_dir), timeout=None)
    check_cancel(folder)

    stem_dir = output_dir / model_id / input_path.stem
    if not stem_dir.is_dir():
        # Demucs may nest under a different layout; search broadly.
        matches = list(output_dir.rglob(f"{input_path.stem}"))
        if matches:
            stem_dir = matches[0].parent
        else:
            raise RuntimeError(localization.t("missing_stem_output"))

    result = {}
    for name in names:
        wav = stem_dir / f"{name}.wav"
        if wav.is_file():
            result[name] = wav
        else:
            raise RuntimeError(localization.t("missing_stem", name=name))
    check_cancel(folder)
    return result
