"""Convert the existing model score; never generate or fill in absent notes."""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import localization

def converter():
    for p in ("/opt/homebrew/bin/abc2midi", shutil.which("abc2midi")):
        if p and os.access(p, os.X_OK):
            return p
    raise RuntimeError(localization.t("abc2midi_missing"))

def read_vlq(data, offset):
    value=0
    for _ in range(4):
        b=data[offset]; offset+=1
        value=(value<<7)|(b&127)
        if b<128: return value,offset
    raise ValueError(localization.t("midi_bad_vlq"))

def note_tracks(path, include_tempo=False, include_controls=False):
    """Read existing note events from SMF 0/1, preserving their beat positions.
    Optionally include existing CC and 14-bit pitch bend events per channel.
    The original .mid retains all other events, including its tempo map."""
    data=Path(path).read_bytes()
    if len(data)<14 or data[:4]!=b"MThd":
        raise ValueError(localization.t("midi_bad_header"))
    hlen, fmt, ntracks, div=struct.unpack_from(">IHHH",data,4)
    if hlen<6 or fmt not in (0,1) or not 1<=ntracks<=256 or not 1<=div<32768:
        raise ValueError(localization.t("midi_unsupported_format"))
    off=8+hlen
    rows=[]
    tempos=[]
    control_count=0
    for track_idx in range(ntracks):
        if data[off:off+4]!=b"MTrk": raise ValueError(localization.t("midi_bad_track"))
        size=struct.unpack_from(">I",data,off+4)[0]; off+=8
        chunk=data[off:off+size]; off+=size
        if len(chunk)!=size: raise ValueError(localization.t("midi_truncated_track"))
        name=localization.t("midi_voice", number=track_idx+1); tick=0; i=0; running=None
        notes=[]; pending={}; controls=[]
        while i<len(chunk):
            delta,i=read_vlq(chunk,i); tick+=delta
            b=chunk[i]
            if b>=128:
                status=b; i+=1
                running=status if status<240 else None
            else:
                if running is None: raise ValueError(localization.t("midi_bad_running"))
                status=running
            if status==0xff:
                mt=chunk[i]; i+=1
                count,i=read_vlq(chunk,i)
                value=chunk[i:i+count]; i+=count
                if len(value)!=count: raise ValueError(localization.t("midi_truncated_meta"))
                if mt==3: name=value.decode("utf-8","replace").strip() or name
                if mt==81 and len(value)==3:
                    tempo=int.from_bytes(value,"big")
                    if tempo>0: tempos.append((tick,tempo))
                if mt==47: break
                continue
            if status in (0xf0,0xf7):
                count,i=read_vlq(chunk,i); i+=count; continue
            if status>=0xf0: raise ValueError(localization.t("midi_unsupported_system"))
            kind,ch=status>>4,status&15
            count=1 if kind in (12,13) else 2
            values=chunk[i:i+count]; i+=count
            if len(values)!=count or any(x>=128 for x in values): raise ValueError(localization.t("midi_bad_event"))
            if include_controls and kind in (11,14):
                controls.append((tick,kind<<4,ch,values[0],values[1]))
                control_count+=1
                if control_count>1_000_000: raise ValueError(localization.t("midi_too_large"))
            if kind not in (8,9): continue
            pitch,vel=values
            key=ch,pitch
            if kind==9 and vel:
                pending.setdefault(key,[]).append((tick,vel))
            elif pending.get(key):
                start,v=pending[key].pop(0)
                if tick>start: notes.append((start,tick,ch,pitch,v))
            else:
                raise ValueError(localization.t("midi_unmatched_off"))
        if any(pending.values()):
            raise ValueError(localization.t("midi_unclosed"))
        if notes:
            for channel in sorted(set(n[2] for n in notes)):
                group=sorted(n for n in notes if n[2]==channel)
                label=name if len(set(n[2] for n in notes))==1 else localization.t("midi_channel", name=name, channel=channel+1)
                row=(label,group,max(tick,max(n[1] for n in group)))
                if include_controls:
                    row=row+([event for event in controls if event[2]==channel],)
                rows.append(row)
    if not rows:
        raise ValueError(localization.t("midi_no_notes"))
    if sum(len(row[1]) for row in rows)>200000:
        raise ValueError(localization.t("midi_too_large"))
    return (div,rows,tempos) if include_tempo else (div,rows)

def export(score, out_dir, job_id, folder):
    if not re.fullmatch(r"[0-9a-f]{32}",job_id): raise ValueError(localization.t("invalid_job_id"))
    if not isinstance(score,str) or not score.strip() or len(score)>2_000_000:
        raise ValueError(localization.t("invalid_score"))
    out_dir.mkdir(parents=True,exist_ok=True)
    base=out_dir/f"YuE2_{job_id}"
    abc=base.with_suffix(".abc")
    midi=base.with_suffix(".mid")
    tsv=base.with_suffix(".notes.tsv")
    # Keep verbatim model artifact. For compatibility add only absent tune index.
    abc.write_text(score,encoding="utf-8")
    if not re.search(r"(?m)^K:\s*\S",score):
        raise ValueError(localization.t("abc_no_key", abc=abc))
    source=folder/"converter_input.abc"
    source.write_text(score if re.search(r"(?m)^X:\s*\d",score) else "X:1\n"+score,encoding="utf-8")
    temp=folder/"converted.mid"
    temp.unlink(missing_ok=True)
    proc=subprocess.run([converter(),str(source),"-NGUI","-o",str(temp)],capture_output=True,text=True,timeout=90)
    report=(proc.stdout or "")+"\n"+(proc.stderr or "")
    (folder/"abc2midi.log").write_text(report,encoding="utf-8")
    if proc.returncode or not temp.exists() or re.search(r"(?im)^\s*error\b",report):
        raise RuntimeError(localization.t("abc_conversion_failed", abc=abc))
    div,rows=note_tracks(temp,include_controls=True)
    # Store existing notes and control events in a manifest for REAPER.
    lines=[f"PPQ\t{div}"]
    for name,notes,end,controls in rows:
        clean=re.sub(r"[\r\n\t]+"," ",name)[:100]
        lines.append(f"TRACK\t{clean}\t{end}")
        lines.extend("N\t"+"\t".join(map(str,n)) for n in notes)
        lines.extend("C\t"+"\t".join(map(str,event)) for event in controls)
    temp_tsv=folder/"converted.tsv"
    temp_tsv.write_text("\n".join(lines)+"\n",encoding="utf-8")
    for src,dst in ((temp,midi),(temp_tsv,tsv)):
        tmp=dst.with_suffix(dst.suffix+".part")
        shutil.copyfile(src,tmp); tmp.replace(dst)
    return {"midi":str(midi),"notes":str(tsv),"abc":str(abc),"tracks":len(rows)}
