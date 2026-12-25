"""Split a finished stereo mix into separate stems using Demucs.

No music is generated. The source file is only analysed and separated into
vocals / drums / bass / other (and optionally piano / guitar).  Stems are
saved as WAV next to the transcription/output folder and can be imported into
REAPER as individual audio tracks.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import localization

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
STEM_NAMES_2 = ("vocals", "no_vocals")


def available_models():
    """Return sorted list of model IDs usable on this machine."""
    return sorted(MODELS)


def default_stems_for(model_id: str) -> int:
    return MODELS[model_id][1]


def stem_names(model_id: str, n_stems: int):
    if n_stems == 2:
        return STEM_NAMES_2
    if n_stems == 6:
        return STEM_NAMES_6
    return STEM_NAMES_4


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
    output_dir.mkdir(parents=True, exist_ok=True)

    demucs = find_demucs(env)

    localization.use_folder(folder)
    bridge.write_state(folder, "running", localization.t("separating"))

    args = list(demucs)
    args += ["-n", model_id, "--out", str(output_dir), "-d", "cpu", "-j", "1"]
    if segment and segment > 0:
        args += ["--segment", str(segment)]
    if n_stems == 2:
        args += ["--two-stems", two_stems_target or "vocals"]
    args += [str(input_path)]

    log_path = folder / "separation.log"
    with log_path.open("ab") as log:
        p = subprocess.run(args, cwd=str(output_dir), env=env,
                           stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    if p.returncode != 0:
        detail = last_log_line(log_path)
        raise RuntimeError(localization.t("process_failed_detail", code=p.returncode, detail=detail or "demucs failed"))

    stem_dir = output_dir / model_id / input_path.stem
    if not stem_dir.is_dir():
        # Demucs may nest under a different layout; search broadly.
        matches = list(output_dir.rglob(f"{input_path.stem}"))
        if matches:
            stem_dir = matches[0].parent
        else:
            raise RuntimeError(localization.t("missing_stem_output"))

    result = {}
    names = stem_names(model_id, n_stems)
    for name in names:
        wav = stem_dir / f"{name}.wav"
        if wav.is_file():
            result[name] = wav
    if not result:
        raise RuntimeError(localization.t("no_stems_produced"))
    return result


def last_log_line(logpath):
    try:
        text = logpath.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines):
        if line and not line.startswith("{"):
            return line[:300]
    return ""
