"""Offline transcription of explicitly selected local audio; no song generation."""
import bisect
from dataclasses import dataclass
import fcntl
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import uuid
import localization
import midi_export
import basic_pitch_transcribe

RUNNER_NAME="transcribe_runner.py"

ENGINE_SHEETSAGE2 = "sheetsage2"
ENGINE_BASIC_PITCH = "basic_pitch"
ENGINES = (ENGINE_SHEETSAGE2, ENGINE_BASIC_PITCH)

@dataclass
class Source:
    path: Path
    name: str
    offset: float
    length: float
    anchor: float

def sources_from_file(path):
    out=[]
    for line in path.read_text(encoding="utf-8").splitlines():
        parts=line.split("\t")
        if len(parts)!=5: raise ValueError(localization.t("invalid_source_manifest"))
        name, filename, offset, length, anchor=parts
        offset,length,anchor=map(float,(offset,length,anchor))
        if not all(math.isfinite(x) for x in (offset,length,anchor)) or offset<0 or length<0:
            raise ValueError(localization.t("invalid_source_time"))
        p=Path(filename).expanduser().resolve(strict=True)
        if not p.is_file(): raise ValueError(localization.t("audio_missing"))
        out.append(Source(p,name[:120] or p.stem,offset,length,anchor))
    if not 1<=len(out)<=24: raise ValueError(localization.t("source_count"))
    return out

def env_for(studio):
    env=dict(os.environ, MLX_ENABLE_TF32="0",HF_HUB_OFFLINE="1",
             HF_HUB_CACHE=str(studio/"models/hf-cache"))
    env["PATH"]="/opt/homebrew/bin:/usr/local/bin:"+env.get("PATH","")
    return env

def available_port():
    try:
        with socket.create_connection(("127.0.0.1",8765),timeout=2): return False
    except ConnectionRefusedError: return True
    except OSError: return False

def gpu_lock_path():
    # lyra.measure.GPUExecution takes the same per-user exclusive flock.
    return Path(tempfile.gettempdir())/f"lyra-gpu-{os.getuid()}.lock"

def gpu_lock_free():
    try: fd=os.open(gpu_lock_path(),os.O_CREAT|os.O_RDWR,0o600)
    except OSError: return False
    try:
        try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError: return False
        fcntl.flock(fd,fcntl.LOCK_UN)
        return True
    finally:
        os.close(fd)

def wait_for_gpu(timeout=20):
    deadline=time.monotonic()+timeout
    while not gpu_lock_free():
        if time.monotonic()>=deadline: return False
        time.sleep(.25)
    return True

def stop_idle_studio(bridge):
    """Only stop the process launched by our bridge; never stop an active job."""
    if not available_port():
        status=bridge.validated_status()
        if status["queue"].get("running") or status["queue"].get("queued") or status["engine"].get("state")=="busy":
            raise RuntimeError(localization.t("studio_active_jobs"))
        try:
            pid=int((bridge.ROOT/"studio.pid").read_text().strip())
            if pid<=1: raise ValueError()
            cmd=subprocess.check_output(["/bin/ps","-p",str(pid),"-o","command="],text=True)
            if str(bridge.STUDIO/".venv/bin/yue2-studio") not in cmd or "--port 8765" not in cmd:
                raise ValueError()
        except (OSError,ValueError,subprocess.SubprocessError):
            raise RuntimeError(localization.t("studio_not_ours"))
        # Verify independently to narrow the race with other clients.
        status=bridge.validated_status()
        if status["queue"].get("running") or status["queue"].get("queued"):
            raise RuntimeError(localization.t("studio_new_job"))
        os.kill(pid,signal.SIGTERM)
        # uvicorn closes the HTTP port before running shutdown hooks, while
        # the old process still unloads models and holds the Lyra GPU lock.
        for _ in range(75):
            if available_port():
                try: os.kill(pid,0)
                except ProcessLookupError: break
            time.sleep(.2)
        else:
            raise RuntimeError(localization.t("idle_studio_stuck"))
    # Never launch the child before the exclusive Lyra GPU lock is released.
    if not wait_for_gpu(30):
        raise RuntimeError(localization.t("other_gpu_process"))

class Cancelled(Exception): pass

ERROR_LINE=re.compile(r"^[A-Za-z_][\w.]*(Error|Exception):")

def last_log_line(logpath):
    try: text=logpath.read_text(encoding="utf-8",errors="replace")
    except OSError: return ""
    lines=[line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines):
        if ERROR_LINE.match(line): return line[:300]
    for line in reversed(lines):
        if line.startswith("{") and line.endswith("}"): continue
        return line[:300]
    return ""

def transient_failure(detail):
    return any(text in detail for text in (
        "owns the GPU","memory pressure","available system memory","new swapping"))

def run_child(cmd, folder, env, logpath, cwd=None, timeout=3600):
    if (folder/"cancel").exists(): raise Cancelled()
    with logpath.open("ab") as log:
        p=subprocess.Popen([str(s) for s in cmd],cwd=cwd,env=env,
                           stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
        start=time.monotonic()
        while p.poll() is None:
            if (folder/"cancel").exists() or time.monotonic()-start>timeout:
                try: os.killpg(p.pid,signal.SIGTERM)
                except ProcessLookupError: pass
                try: p.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    try: os.killpg(p.pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                    p.wait()
                if (folder/"cancel").exists(): raise Cancelled()
                raise RuntimeError(localization.t("transcribe_timeout"))
            time.sleep(.4)
        if p.returncode:
            detail=last_log_line(logpath)
            if detail:
                raise RuntimeError(localization.t("process_failed_detail", code=p.returncode, detail=detail))
            raise RuntimeError(localization.t("process_failed_log", code=p.returncode, log=logpath.name))

def find_tool(name,env):
    path=shutil.which(name,path=env["PATH"])
    if not path: raise RuntimeError(localization.t("tool_missing", name=name))
    return path

def check_cli(studio,env,folder):
    executable=studio/".venv/bin/mlx-yue"
    if not executable.is_file(): raise RuntimeError(localization.t("cli_missing"))
    p=subprocess.run([str(executable),"transcribe","--help"],cwd=studio,env=env,
                     capture_output=True,text=True,timeout=60)
    helptext=p.stdout+"\n"+p.stderr
    (folder/"cli-help.txt").write_text(helptext,encoding="utf-8")
    if p.returncode or any(flag not in helptext for flag in ("--output","--task","--offline","--memory-budget-gib")):
        raise RuntimeError(localization.t("cli_lacks_flags"))
    python=studio/".venv/bin/python"
    runner=studio.parent/RUNNER_NAME
    if not python.is_file() or not runner.is_file():
        raise RuntimeError(localization.t("runner_missing", runner=RUNNER_NAME, parent=studio.parent))
    probe=subprocess.run([str(python),str(runner),"--check"],cwd=studio,env=env,
                         capture_output=True,text=True,timeout=180)
    (folder/"runner-check.txt").write_text((probe.stdout+"\n"+probe.stderr).strip()+"\n",encoding="utf-8")
    if probe.returncode:
        raise RuntimeError(localization.t("runner_probe_failed"))
    return executable,helptext

def clip_audio(source,dest,folder,env,log,max_seconds=300):
    ffmpeg=find_tool("ffmpeg",env)
    ffprobe=find_tool("ffprobe",env)
    p=subprocess.run([ffprobe,"-v","error","-show_entries","format=duration","-of","json",str(source.path)],
                     capture_output=True,text=True,timeout=30,env=env)
    try: duration=float(json.loads(p.stdout)["format"]["duration"])
    except Exception as e: raise RuntimeError(localization.t("duration_failed", name=source.name)) from e
    length=source.length or duration-source.offset
    if not math.isfinite(duration) or length<=0 or source.offset+length>duration+.1:
        raise RuntimeError(localization.t("invalid_crop", name=source.name))
    if length>max_seconds:
        raise RuntimeError(localization.t("source_too_long", name=source.name, seconds=max_seconds))
    # No effects, no replacement of silence, no synthesized material.
    cmd=[ffmpeg,"-nostdin","-hide_banner","-loglevel","error","-y","-i",source.path,
         "-ss",f"{source.offset:.9f}","-t",f"{length:.9f}","-map","0:a:0","-vn","-c:a","pcm_s16le",dest]
    run_child(cmd,folder,env,log,timeout=180)
    return length

def build_cli(exe,helptext,source,out,task,budget,studio):
    # Run the bundled runner with the installed lyra pipeline: mlx-yue's
    # transcribe CLI has no low-memory option and uses the strict guard that
    # aborts on transient warn-level memory pressure on 16 GB Macs.
    args=[exe.parent/"python",studio.parent/RUNNER_NAME,source,"--output",out,"--task",task,
          "--offline","--memory-budget-gib",budget]
    if "--cache-dir" in helptext: args += ["--cache-dir",studio/"models/hf-cache"]
    return args

def tick_converter(div,tempos):
    # Standard MIDI default tempo is 500,000 us/QN; honor all file tempo events.
    table={0:500000}
    for tick,us in tempos: table[tick]=us
    ticks=sorted(table)
    times=[0.0]
    for i in range(1,len(ticks)):
        times.append(times[-1]+(ticks[i]-ticks[i-1])*table[ticks[i-1]]/div/1e6)
    def convert(tick):
        i=bisect.bisect_right(ticks,tick)-1
        return times[i]+(tick-ticks[i])*table[ticks[i]]/div/1e6
    return convert

def timed_rows(mid,name,anchor,length):
    div,rows,tempos=midi_export.note_tracks(mid,include_tempo=True)
    t=tick_converter(div,tempos)
    result=[]
    for voice,notes,end in rows:
        # Preserve actual model timing; do not invent or retime unrecognized notes.
        existing=[]
        for st,en,ch,pitch,vel in notes:
            a,b=t(st),t(en)
            # Never add content beyond the supplied audio region.
            if a>=length or b<=a: continue
            b=min(b,length)
            if b>a: existing.append((a,b,ch,pitch,vel))
        if existing:
            label=re.sub(r"[\r\n\t]+"," ",f"{name} | {voice}")[:150]
            result.append((label,anchor,length,existing))
    return result

def choose_midi(out):
    preferred=[out/"score.mid",out/"score.midi"]
    for p in preferred:
        if p.is_file(): return p
    candidates=sorted([p for p in out.glob("*.mid") if p.is_file()]+[p for p in out.glob("*.midi") if p.is_file()])
    return candidates[0] if len(candidates)==1 else None

def write_manifest(path,rows):
    if not rows: raise RuntimeError(localization.t("no_note_tracks"))
    if sum(len(x[3]) for x in rows)>200000: raise RuntimeError(localization.t("too_many_notes"))
    lines=["SECONDS"]
    for label,anchor,end,notes in rows:
        lines.append(f"TRACK\t{label}\t{end:.9f}\t{anchor:.9f}")
        lines.extend(f"N\t{a:.9f}\t{b:.9f}\t{ch}\t{pitch}\t{vel}" for a,b,ch,pitch,vel in notes)
    tmp=path.with_suffix(".tmp");tmp.write_text("\n".join(lines)+"\n",encoding="utf-8");tmp.replace(path)

def separate(source,clip,folder,out,env,bridge,budget):
    exe=bridge.ROOT/"separation/bin/python"
    if not exe.exists(): raise RuntimeError(localization.t("separator_missing"))
    sep_env=dict(env)
    # Demucs is a local audio separator; it does not generate music.
    sep_env.pop("HF_HUB_OFFLINE",None)
    sep_env["TORCH_HOME"]=str(bridge.ROOT/"separation-cache")
    localization.use_folder(folder)
    bridge.write_state(folder,"running",localization.t("separating"))
    run_child([exe,"-m","demucs","-n","htdemucs","-d","cpu","-j","1","--shifts","0",
               "--segment","7","-o",out,clip],folder,sep_env,folder/"separator.log")
    return out/"htdemucs"/clip.stem

def _read_basic_pitch_params(folder):
    """Read Basic Pitch sensitivity parameters from request folder, with defaults."""
    def f(key, default):
        try:
            return float((folder / (key + ".txt")).read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return default
    def b(key, default):
        try:
            return (folder / (key + ".txt")).read_text(encoding="utf-8").strip().lower() in ("1","true","yes","y","on")
        except OSError:
            return default
    return {
        "onset_threshold": f("bp_onset_threshold", 0.5),
        "frame_threshold": f("bp_frame_threshold", 0.3),
        "min_note_length_ms": f("bp_min_note_length_ms", 127.7),
        "min_freq": f("bp_min_freq", None),
        "max_freq": f("bp_max_freq", None),
        "melodia_trick": b("bp_melodia_trick", True),
        "include_pitch_bends": b("bp_include_pitch_bends", True),
        "multiple_pitch_bends": b("bp_multiple_pitch_bends", False),
        "midi_tempo": f("bp_midi_tempo", 120.0),
    }


def _transcribe_basic_pitch(clip, name, length, anchor, output, idx, total, folder, env, bridge, params):
    """Transcribe a single audio clip using Basic Pitch; return recognized timed rows."""
    safe_name=re.sub(r'[^\w.-]+','_',name)[:70] or 'source'
    out = output / f"{idx:02}_{safe_name}"
    if out.exists():
        import shutil as _shutil
        _shutil.rmtree(out)
    out.mkdir()
    if (folder / "cancel").exists():
        raise Cancelled()
    midi_path = basic_pitch_transcribe.transcribe_with_basic_pitch(
        clip, out, env,
        onset_threshold=params["onset_threshold"],
        frame_threshold=params["frame_threshold"],
        min_note_length_ms=params["min_note_length_ms"],
        min_freq=params["min_freq"],
        max_freq=params["max_freq"],
        melodia_trick=params["melodia_trick"],
        include_pitch_bends=params["include_pitch_bends"],
        multiple_pitch_bends=params["multiple_pitch_bends"],
        midi_tempo=params["midi_tempo"],
    )
    recognized = timed_rows(midi_path, name, anchor, length)
    if not recognized:
        raise RuntimeError(localization.t("no_valid_notes"))
    return recognized


def run(folder,bridge):
    localization.use_folder(folder)
    task=(folder/"task.txt").read_text().strip()
    if task not in ("full","melody-full","melody-vocal"): raise ValueError(localization.t("invalid_transcription_task"))
    budget=float((folder/"budget.txt").read_text().strip())
    if not 6<=budget<=12: raise ValueError(localization.t("transcription_budget"))
    mode=(folder/"transcribe_mode.txt").read_text().strip()
    if mode not in ("files","items","split"): raise ValueError(localization.t("invalid_transcription_mode"))
    sources=sources_from_file(folder/"sources.txt")
    if mode=="split" and len(sources)!=1: raise ValueError(localization.t("choose_one_for_split"))
    engine=(folder/"engine.txt").read_text().strip() if (folder/"engine.txt").exists() else ENGINE_SHEETSAGE2
    if engine not in ENGINES:
        raise ValueError(localization.t("invalid_transcription_engine"))
    bp_params = _read_basic_pitch_params(folder)
    env=env_for(bridge.STUDIO)
    bridge.write_state(folder,"starting",localization.t("checking_cli"))
    exe=None; helptext=""
    if engine==ENGINE_SHEETSAGE2:
        exe,helptext=check_cli(bridge.STUDIO,env,folder)
        (folder/"cli-help.txt").write_text(helptext,encoding="utf-8")
    stop_idle_studio(bridge)
    run_id=uuid.uuid4().hex
    output=bridge.MEDIA/f"Transcription_{run_id}"
    output.mkdir(parents=True,exist_ok=False)
    rows=[]; warnings=[]
    try:
        work=[]
        for idx,src in enumerate(sources,1):
            localization.use_folder(folder)
            if (folder/"cancel").exists(): raise Cancelled()
            bridge.write_state(folder,"running",localization.t("preparing_audio", index=idx, total=len(sources)))
            clip=folder/f"source_{idx:02}.wav"
            length=clip_audio(src,clip,folder,env,folder/f"source_{idx:02}.log",180 if mode=="split" else 300)
            if mode=="split":
                stems=separate(src,clip,folder,output/"Stems",env,bridge,budget)
                for name in ("bass","vocals","other"):
                    p=stems/f"{name}.wav"
                    if p.is_file(): work.append((p,name,length,src.anchor))
                    else: warnings.append(localization.t("missing_stem", name=name))
                if (stems/"drums.wav").is_file(): warnings.append(localization.t("drums_audio_only"))
            else:
                work.append((clip,src.name,length,src.anchor))
        for idx,(clip,name,length,anchor) in enumerate(work,1):
            localization.use_folder(folder)
            if (folder/"cancel").exists(): raise Cancelled()
            bridge.write_state(folder,"running",localization.t("transcribing_item", index=idx, total=len(work), name=name),fraction=(idx-1)/len(work))
            # Each subprocess exits before the next starts, releasing MLX memory.
            logpath=folder/f"transcribe_{idx:02}.log"
            try:
                if engine==ENGINE_BASIC_PITCH:
                    recognized=_transcribe_basic_pitch(clip, name, length, anchor, output, idx, len(work), folder, env, bridge, bp_params)
                else:
                    out=None
                    for attempt in (1,2):
                        safe_name=re.sub(r'[^\w.-]+','_',name)[:70] or 'source'
                        out=output/f"{idx:02}_{safe_name}"
                        if out.exists(): shutil.rmtree(out)
                        out.mkdir()
                        if (folder/"cancel").exists(): raise Cancelled()
                        if not wait_for_gpu(20):
                            raise RuntimeError(localization.t("other_gpu_process"))
                        try:
                            run_child(build_cli(exe,helptext,clip,out,task,budget,bridge.STUDIO),folder,env,
                                      logpath,cwd=bridge.STUDIO)
                            break
                        except RuntimeError as e:
                            if attempt==1 and transient_failure(str(e)):
                                time.sleep(3)
                                if (folder/"cancel").exists(): raise Cancelled()
                                continue
                            raise
                    mid=choose_midi(out)
                    if mid is None:
                        abc=out/"score.abc"
                        if not abc.is_file(): raise RuntimeError(localization.t("no_score_or_midi"))
                        conversion=folder/f"convert_{idx:02}";conversion.mkdir()
                        converted=midi_export.export(abc.read_text(encoding="utf-8"),out,uuid.uuid4().hex,conversion)
                        mid=Path(converted["midi"])
                    recognized=timed_rows(mid,name,anchor,length)
                    if not recognized: raise RuntimeError(localization.t("no_valid_notes"))
                rows.extend(recognized)
            except Cancelled: raise
            except Exception as e:
                warnings.append(f"{name}: {e}")
        if not rows:
            raise RuntimeError(localization.t("no_tracks_summary", warnings="; ".join(warnings), output=output))
        manifest=output/"combined.notes.tsv"
        write_manifest(manifest,rows)
        bridge.write_state(folder,"done",(localization.t("transcription_ready") if not warnings else "; ".join(warnings)),
                           notes=manifest,tracks=len(rows),export_dir=output)
    except Cancelled:
        bridge.write_state(folder,"cancelled",localization.t("transcription_cancelled"),export_dir=output)
