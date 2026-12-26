"""Optional Basic Pitch (Spotify) audio-to-MIDI transcription.

Lightweight, CPU-friendly polyphonic transcription. Works well on isolated
stems (vocals, bass, piano, guitar) and monophonic lines. Uses its own Python
environment rather than modifying the Studio environment.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import localization

def basic_pitch_python():
    """The installer places the environment next to this installed module."""
    python = Path(__file__).resolve().parent / "basic_pitch_env" / "bin" / "python"
    if not python.is_file() or not os.access(python, os.X_OK):
        raise RuntimeError(localization.t("basic_pitch_missing"))
    return str(python)


def is_available(env):
    """Return True only if the dedicated Python can import Basic Pitch."""
    try:
        subprocess.run([basic_pitch_python(), "-c", "from basic_pitch.inference import predict"],
                       capture_output=True, text=True, timeout=30, env=env, check=True)
        return True
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return False


def find_ffmpeg(env):
    path = shutil.which("ffmpeg", path=env.get("PATH", ""))
    if not path:
        raise RuntimeError(localization.t("tool_missing", name="ffmpeg"))
    return path


def transcribe_with_basic_pitch(audio_path, output_dir, env,
                                onset_threshold=0.5, frame_threshold=0.3,
                                min_note_length_ms=127.7, min_freq=None,
                                max_freq=None, melodia_trick=True,
                                include_pitch_bends=True, multiple_pitch_bends=False,
                                midi_tempo=120.0):
    """Run Basic Pitch inference on audio_path, writing a .mid into output_dir.

    Returns the Path to the produced MIDI file, or raises RuntimeError.
    """
    python = basic_pitch_python()

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    script = (
        "import sys, json\n"
        "from pathlib import Path\n"
        "from basic_pitch.inference import predict\n"
        "from basic_pitch import ICASSP_2022_MODEL_PATH\n"
        "audio = sys.argv[1]; out_dir = sys.argv[2]\n"
        "onset_thresh = float(sys.argv[3]); frame_thresh = float(sys.argv[4])\n"
        "min_note_len = float(sys.argv[5])\n"
        "melodia = sys.argv[6] == 'true'\n"
        "pitch_bends = sys.argv[7] == 'true'\n"
        "multiple_pb = sys.argv[8] == 'true'\n"
        "midi_tempo = float(sys.argv[9])\n"
        "min_freq = float(sys.argv[10]) if sys.argv[10] != 'None' else None\n"
        "max_freq = float(sys.argv[11]) if sys.argv[11] != 'None' else None\n"
        "model_output, midi_data, note_events = predict(\n"
        "    audio, model_or_model_path=ICASSP_2022_MODEL_PATH,\n"
        "    onset_threshold=onset_thresh, frame_threshold=frame_thresh,\n"
        "    minimum_note_length=min_note_len, melodia_trick=melodia,\n"
        "    multiple_pitch_bends=pitch_bends and multiple_pb,\n"
        "    minimum_frequency=min_freq, maximum_frequency=max_freq,\n"
        "    midi_tempo=midi_tempo)\n"
        "if not pitch_bends:\n"
        "    for instrument in midi_data.instruments:\n"
        "        instrument.pitch_bends.clear()\n"
        "midi_path = Path(out_dir) / 'basic_pitch.mid'\n"
        "midi_data.write(str(midi_path))\n"
        "print(json.dumps({'notes': len(note_events), 'midi': str(midi_path)}))\n"
    )

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(script)
        script_path = tf.name

    try:
        args = [
            python, script_path,
            str(audio_path), str(output_dir),
            str(onset_threshold), str(frame_threshold),
            str(min_note_length_ms),
            "true" if melodia_trick else "false",
            "true" if include_pitch_bends else "false",
            "true" if multiple_pitch_bends else "false",
            str(midi_tempo),
            str(min_freq if min_freq is not None else "None"),
            str(max_freq if max_freq is not None else "None"),
        ]
        log_path = output_dir / "basic_pitch.log"
        with log_path.open("w") as log:
            p = subprocess.run(args, capture_output=False, stdout=log, stderr=log,
                               env=env, timeout=3600)
        if p.returncode != 0:
            detail = ""
            try:
                detail = log_path.read_text(encoding="utf-8", errors="replace")[-500:]
            except OSError:
                pass
            raise RuntimeError(localization.t("process_failed_detail", code=p.returncode, detail=detail))
    finally:
        try:
            os.unlink(script_path)
        except OSError:
            pass

    midi_path = output_dir / "basic_pitch.mid"
    if not midi_path.is_file():
        raise RuntimeError(localization.t("no_valid_notes"))
    return midi_path
