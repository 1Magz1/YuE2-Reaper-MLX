#!/usr/bin/env python3
"""Local adapter for the documented YuE2 Studio HTTP API; no music engine here."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import threading
import queue
import uuid
import localization
import midi_export
import stem_separation
from process_control import Cancelled, check_cancel
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8765"
HOME = Path.home()
ROOT = HOME / "Library/Application Support/YuE2 REAPER"
STUDIO = ROOT / "Studio"
MEDIA = HOME / "Music/YuE2 REAPER"
# Ignore proxy environment variables and refuse redirects away from the local API.
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

def request(path, method="GET", payload=None, timeout=10):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with OPENER.open(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", {}).get("message", str(e))
        except Exception:
            msg = str(e)
        raise RuntimeError(f"HTTP {e.code}: {msg}") from e

# Native Ultimate Music Studio (UMS) is a separate application from the
# legacy MLX server. Model installs are delegated to UMS, never to the MLX directory.
UMS_BASE = "http://127.0.0.1:8791/mcp"

def ums_rpc(method, params, request_id):
    body = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
    req = urllib.request.Request(UMS_BASE, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Accept": "application/json, text/event-stream"})
    try:
        with OPENER.open(req, timeout=10) as response:
            raw = response.read(4_000_001)
            if len(raw) > 4_000_000:
                raise RuntimeError(localization.t("ums_invalid"))
            if response.headers.get_content_type() == "text/event-stream":
                # Streamable HTTP may return one JSON-RPC message as an SSE event.
                messages = []
                for event in re.split(r"\r?\n\r?\n", raw.decode("utf-8")):
                    data = "\n".join(line[5:].lstrip() for line in event.splitlines()
                                     if line.startswith("data:"))
                    if data:
                        messages.append(json.loads(data))
                result = next((item for item in messages if isinstance(item, dict)
                               and item.get("id") == request_id), None)
            else:
                result = json.loads(raw)
    except urllib.error.URLError as e:
        if isinstance(e, urllib.error.HTTPError):
            raise RuntimeError(f"UMS HTTP {e.code}") from e
        raise RuntimeError(localization.t("ums_unreachable")) from e
    if not isinstance(result, dict) or result.get("id") != request_id:
        raise RuntimeError(localization.t("ums_invalid"))
    if "error" in result:
        raise UMSRPCError(f"UMS: {result['error']}", result)
    if not isinstance(result.get("result"), dict):
        raise RuntimeError(localization.t("ums_invalid"))
    return result["result"]

class UMSRPCError(RuntimeError):
    def __init__(self, message, response):
        super().__init__(message)
        self.response = response


class UMSResponseFormatError(RuntimeError):
    def __init__(self, name, response):
        super().__init__(f"{localization.t('ums_invalid')}: {name}")
        self.response = response


def ums_tool(name, request_id, arguments=None):
    if name not in ("studio_status", "music_recipe_list", "music_recipe_get",
                    "music_recipe_install", "music_recipe_install_cancel"):
        raise ValueError("Unsupported UMS tool")
    result = ums_rpc("tools/call", {"name": name, "arguments": arguments or {}}, request_id)
    if result.get("isError"):
        raise UMSRPCError(f"UMS {name}: {result.get('content', '')}", result)
    structured = result.get("structuredContent")
    if isinstance(structured, (dict, list)):
        return structured
    content = result.get("content")
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                try:
                    parsed = json.loads(item["text"])
                    if isinstance(parsed, (dict, list)):
                        return parsed
                except (KeyError, TypeError, ValueError):
                    continue
        # Mutation acknowledgements may be plain text. They are not a
        # completion signal: we always poll the profile before reporting ready.
        if name in ("music_recipe_install", "music_recipe_install_cancel") and any(
                isinstance(item, dict) and item.get("type") == "text"
                and isinstance(item.get("text"), str) and item["text"].strip()
                for item in content):
            return {"acknowledged": True}
    raise UMSResponseFormatError(name, result)


def ums_read_tool(name, request_id, arguments=None):
    if name not in ("studio_status", "music_recipe_list", "music_recipe_get"):
        raise ValueError("Read-only UMS discovery")
    return ums_tool(name, request_id, arguments)


def ums_rest_profile(engine, model):
    """Documented read-only REST route, if MCP's compact text is not JSON."""
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", value) for value in (engine, model)):
        raise RuntimeError(localization.t("ums_invalid"))
    req = urllib.request.Request(
        f"http://127.0.0.1:8791/v1/music/recipes/{engine}/profiles/{model}",
        headers={"Accept": "application/json"})
    with OPENER.open(req, timeout=10) as response:
        raw = response.read(4_000_001)
        if len(raw) > 4_000_000:
            raise RuntimeError(localization.t("ums_invalid"))
        return json.loads(raw)


def ums_validate_profile(result, args):
    if not isinstance(result, dict):
        raise UMSResponseFormatError("music_recipe_get", result)
    profile = result.get("profile", result)
    if not isinstance(profile, dict) or type(profile.get("ready")) is not bool:
        raise UMSResponseFormatError("music_recipe_get", result)
    for k, expected in args.items():
        if k in profile and profile[k] != expected:
            raise RuntimeError(localization.t("ums_invalid"))
    return profile



def ums_connect():
    info = ums_rpc("initialize", {
        "protocolVersion": "2025-03-26", "capabilities": {},
        "clientInfo": {"name": "YuE2 REAPER", "version": "0.3"}
    }, 1)
    if not isinstance(info.get("serverInfo"), dict):
        raise RuntimeError(localization.t("ums_invalid"))
    return info["serverInfo"]


def ums_profile_rows(catalogue):
    """Flatten the verified recipe catalogue for the Lua UI (no paths or URLs)."""
    profiles = catalogue.get("profiles") if isinstance(catalogue, dict) else None
    if not isinstance(profiles, list) or not profiles:
        raise RuntimeError(localization.t("ums_invalid"))
    rows, seen = [], set()
    for profile in profiles:
        if not isinstance(profile, dict):
            raise RuntimeError(localization.t("ums_invalid"))
        engine, model, family = (profile.get(k) for k in ("engine", "model", "family"))
        if not all(isinstance(k, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", k)
                   for k in (engine, model, family)):
            raise RuntimeError(localization.t("ums_invalid"))
        key = (engine, model)
        if key in seen:
            raise RuntimeError(localization.t("ums_invalid"))
        seen.add(key)
        def label(name, default):
            value = profile.get(name)
            value = value if isinstance(value, str) and value else default
            return re.sub(r"[\x00-\x1f\x7f#]", " ", value)[:200]
        if type(profile.get("ready")) is not bool or type(profile.get("installable")) is not bool:
            raise RuntimeError(localization.t("ums_invalid"))
        missing = profile.get("missing_bytes")
        if type(missing) is not int or missing < 0:
            missing = -1
        rows.append("\t".join([engine, model, family, label("title", family),
                               label("engine_title", engine), label("variant", model),
                               "1" if profile["ready"] else "0",
                               "1" if profile["installable"] else "0", str(missing)]))
    return "\n".join(rows) + "\n"


# Read-only endpoints from the UMS 6.1.0 application. These classic catalogues
# are independent of the new music_recipe_list catalogue (Flash).
UMS_EXTRA_CATALOGUES = (
    ("acestep-cpp", "/v1/music/native/acestep-cpp/profiles", "ace_step", "ACE-Step"),
    ("minimaxmusic-cpp", "/v1/music/native/minimaxmusic-cpp/profiles", "minimax_music3", "MiniMax Music 3"),
    ("audio.cpp", "/v1/music/audio-cpp/models", "", ""),
    ("hotstep", "/v1/music/native/hotstep/profiles", "", ""),
)

# Aliases for known classic IDs, not an inventory: no entry is displayed
# unless its profile actually appears in a live response.
UMS_CLASSIC_FAMILIES = {
    "ace_step": ("ace_step", "ACE-Step"),
    "acestep": ("ace_step", "ACE-Step"),
    "ace-step": ("ace_step", "ACE-Step"),
    "hotstep-ace-step-1.5": ("ace_step", "ACE-Step"),
    "minimax_music3": ("minimax_music3", "MiniMax Music 3"),
    "hotstep-minimax-music3": ("minimax_music3", "MiniMax Music 3"),
    "stable_audio": ("stable_audio", "Stable Audio 3"),
    "stable-audio-3-medium": ("stable_audio_medium", "Stable Audio 3 Medium"),
    "heartmula": ("heartmula", "HeartMuLa"),
    "heartmula-3b-q8_0": ("heartmula", "HeartMuLa"),
    "mulacover": ("mulacover", "MuLaCover"),
    "heartmula-mulacover": ("mulacover", "MuLaCover"),
    "minimax_h3": ("minimax_h3", "MiniMax-H3"),
    "midashenglm_gen": ("midashenglm_gen", "MiDashengLM-Gen"),
    "magenta_realtime_2": ("magenta_realtime_2", "Magenta RealTime 2"),
    "vevo2": ("vevo2", "Vevo2"),
    "soulx_singer": ("soulx_singer", "SoulX-Singer SVS"),
    "soulx_singer_svc": ("soulx_singer_svc", "SoulX-Singer SVC"),
    "yue2": ("yue2_native", "YuE2 (UMS)"),
    "hotstep-yue2-q4-k-m": ("yue2_native", "YuE2 (UMS)"),
}


def ums_classic_rows(engine, response, fixed_family="", fixed_title=""):
    """Normalise only identified profiles with an explicit ready flag."""
    if isinstance(response, dict):
        candidates = response.get("models" if engine == "audio.cpp" else "profiles")
        if not isinstance(candidates, list):
            candidates = response.get("profiles" if engine == "audio.cpp" else "models")
    else:
        candidates = response
    if not isinstance(candidates, list):
        raise UMSResponseFormatError(engine, response)
    profiles = []
    for row in candidates:
        if not isinstance(row, dict):
            continue
        model = row.get("id") or row.get("model") or row.get("profile_id")
        if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", model):
            continue
        if type(row.get("ready")) is not bool:
            continue
        recipe = row.get("recipe")
        recipe = recipe if isinstance(recipe, dict) else {}
        family, title = fixed_family, fixed_title
        if not family:
            declared = recipe.get("family")
            if not isinstance(declared, str):
                declared = row.get("family")
            alias = UMS_CLASSIC_FAMILIES.get(model)
            if not alias and isinstance(declared, str):
                alias = UMS_CLASSIC_FAMILIES.get(declared)
            if alias:
                family, title = alias
            elif isinstance(declared, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", declared):
                family, title = declared, recipe.get("title") or row.get("title") or row.get("label") or declared
            else:
                family, title = model, row.get("title") or row.get("label") or model
        # Common Flash profiles are managed by the primary recipe API.
        if family == "ace_music" or model.startswith("ace_music_") or "flash" in model.lower():
            continue
        profiles.append({
            "engine": engine, "model": model, "family": family, "title": title,
            "engine_title": recipe.get("engine_title") or engine,
            "variant": recipe.get("variant") or row.get("variant") or row.get("label") or model,
            "ready": row["ready"], "installable": row.get("installable") is True,
            "missing_bytes": row.get("missing_bytes"),
            "catalogue_only": True,
        })
    return profiles


def ums_read_extra_catalogues(folder):
    profiles, diagnostics, failed = [], {}, []
    for engine, path, family, title in UMS_EXTRA_CATALOGUES:
        check_cancel(folder)
        try:
            req = urllib.request.Request("http://127.0.0.1:8791" + path,
                                         headers={"Accept": "application/json"})
            with OPENER.open(req, timeout=10) as response:
                raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    raise RuntimeError(localization.t("ums_invalid"))
                result = json.loads(raw)
            diagnostics[engine] = {"response": result}
            rows = ums_classic_rows(engine, result, family, title)
            if not rows:
                diagnostics[engine]["note"] = "No identified profiles with ready flag"
            profiles.extend(rows)
        except Exception as e:
            diagnostics.setdefault(engine, {})["error"] = str(e)
            failed.append(engine)
    (folder / "ums_extra_catalogues.json").write_text(
        json.dumps(diagnostics, ensure_ascii=False, indent=2), encoding="utf-8")
    return profiles, failed



def ums_publish_catalogue(folder, server, catalogue, extra_profiles=None, failed=()):
    rows = ums_profile_rows(catalogue)
    cache = ROOT / "ums_profiles.tsv"
    seen = {(row["engine"], row["model"]) for row in catalogue["profiles"]}
    # An install refresh updates recipe state only. Preserve classic rows
    # rather than silently dropping the expanded catalogue.
    if cache.exists():
        for line in cache.read_text(encoding="utf-8").splitlines():
            fields = line.split("\t")
            if len(fields) == 10 and fields[-1] == "catalogue" and (
                    extra_profiles is None or fields[0] in failed):
                key = tuple(fields[:2])
                if key not in seen:
                    rows += line + "\n"
                    seen.add(key)
    for profile in extra_profiles or []:
        key = (profile["engine"], profile["model"])
        if key in seen:
            continue
        rows += ums_profile_rows({"profiles": [profile]}).rstrip("\n") + "\tcatalogue\n"
        seen.add(key)
    path = folder / "model_catalog.json"
    path.write_text(json.dumps({"server": server, "catalogue": catalogue},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    temp = ROOT / "ums_profiles.tmp"
    temp.write_text(rows, encoding="utf-8")
    temp.replace(ROOT / "ums_profiles.tsv")


def ums_catalogue(folder):
    check_cancel(folder)
    server = ums_connect()
    check_cancel(folder)
    ums_read_tool("studio_status", 2)
    check_cancel(folder)
    catalogue = ums_read_tool("music_recipe_list", 3)
    ums_profile_rows(catalogue)
    profiles, failed = ums_read_extra_catalogues(folder)
    check_cancel(folder)
    ums_publish_catalogue(folder, server, catalogue, profiles, failed)
    message = localization.t("ums_catalogue_ready") + " " + localization.t("ums_extra_profiles", count=len(profiles))
    if failed:
        message += " " + localization.t("ums_extra_failed", engines=", ".join(failed))
    write_state(folder, "done", message, ums_catalogue=1)


def ums_install_profile(folder):
    """Explicitly install one current recipe profile; never generate audio."""
    check_cancel(folder)
    engine, model = read_input(folder, "ums_engine"), read_input(folder, "ums_model")
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", value) for value in (engine, model)):
        raise RuntimeError(localization.t("ums_invalid"))
    args = {"engine": engine, "model": model}
    server = ums_connect()
    check_cancel(folder)
    catalogue = ums_read_tool("music_recipe_list", 2)
    ums_profile_rows(catalogue)
    if not any(row["engine"] == engine and row["model"] == model for row in catalogue["profiles"]):
        raise RuntimeError(localization.t("ums_profile_missing"))

    use_rest = False

    def details():
        nonlocal use_rest
        if not use_rest:
            try:
                result = ums_read_tool("music_recipe_get", 3, dict(args, response_format="detailed"))
                return ums_validate_profile(result, args)
            except (UMSResponseFormatError, UMSRPCError) as e:
                # Preserve the actual shape for diagnosis, without ever
                # retrying a mutating request or guessing its result.
                (folder / "ums_profile_mcp.json").write_text(
                    json.dumps(e.response, ensure_ascii=False, indent=2), encoding="utf-8")
                use_rest = True
        try:
            result = ums_rest_profile(engine, model)
            return ums_validate_profile(result, args)
        except Exception as e:
            if isinstance(e, UMSResponseFormatError):
                (folder / "ums_profile_rest.json").write_text(
                    json.dumps(e.response, ensure_ascii=False, indent=2), encoding="utf-8")
            raise RuntimeError(localization.t("ums_profile_format_failed", error=e)) from e

    def finish(state, key):
        try:
            catalogue = ums_read_tool("music_recipe_list", 6)
            ums_publish_catalogue(folder, server, catalogue)
        except Exception as e:
            write_state(folder, state, localization.t("ums_download_refresh_failed",
                        message=localization.t(key), error=e))
        else:
            write_state(folder, state, localization.t(key), ums_catalogue=1)

    def transfer(profile):
        value = profile.get("download")
        return value if isinstance(value, dict) else {}

    profile = details()
    if profile["ready"]:
        finish("done", "ums_download_done")
        return
    if profile.get("installable") is not True:
        raise RuntimeError(localization.t("ums_profile_unavailable"))
    if profile.get("installing") is True or transfer(profile).get("status") in ("queued", "downloading", "running", "verifying"):
        raise RuntimeError(localization.t("ums_download_already_running"))
    check_cancel(folder)
    write_state(folder, "running", localization.t("ums_download_start"))
    try:
        ums_tool("music_recipe_install", 4, args)
    except Exception as e:
        # A request can reach Studio even if its reply is lost. Never resubmit
        # or cancel automatically when ownership is uncertain.
        raise RuntimeError(localization.t("ums_download_submit_unknown", error=e)) from e
    started = time.monotonic()
    cancel_sent = False
    cancel_at = 0
    while True:
        profile = details()
        if profile["ready"]:
            finish("done", "ums_download_done")
            return
        if (folder / "cancel").exists() and not cancel_sent:
            write_state(folder, "running", localization.t("ums_download_cancel_wait"))
            try:
                ums_tool("music_recipe_install_cancel", 5, args)
            except Exception:
                if details()["ready"]:
                    finish("done", "ums_download_done")
                    return
                raise
            cancel_sent = True
            cancel_at = time.monotonic()
            # Use a fresh server response, not the pre-cancel status.
            profile = details()
            if profile["ready"]:
                finish("done", "ums_download_done")
                return
        download = transfer(profile)
        status = download.get("status")
        installing = profile.get("installing")
        error = download.get("error") or profile.get("error")
        if cancel_sent and (status in ("cancelled", "canceled") or installing is False):
            finish("cancelled", "ums_download_cancelled")
            return
        if error or status in ("failed", "error"):
            raise RuntimeError(localization.t("ums_download_error", error=error or status))
        if cancel_sent:
            if time.monotonic() - cancel_at > 60:
                raise RuntimeError(localization.t("ums_download_cancel_unknown"))
        elif installing is not True and (installing is False or download.get("done") is True or status in ("cancelled", "canceled")) and time.monotonic() - started > 15:
            raise RuntimeError(localization.t("ums_download_not_ready"))
        elif installing is None and not download and time.monotonic() - started > 60:
            raise RuntimeError(localization.t("ums_download_not_ready"))
        if not cancel_sent:
            fields = {}
            text = localization.t("ums_download_running")
            got, total = download.get("downloaded_bytes"), download.get("total_bytes")
            if type(got) is int and type(total) is int and 0 <= got <= total and total > 0:
                fields["fraction"] = got / total
                text = localization.t("ums_download_bytes", got=f"{got / 1073741824:.2f}",
                                      total=f"{total / 1073741824:.2f}")
            write_state(folder, "running", text, **fields)
        time.sleep(2)



def write_state(folder, state, message="", **fields):
    def clean(x):
        return str(x).replace("\r", " ").replace("\n", " ")
    data = dict(state=state, message=message, **fields)
    tmp = folder / "state.tmp"
    tmp.write_text("\n".join(f"{k}={clean(v)}" for k, v in data.items())+"\n", encoding="utf-8")
    tmp.replace(folder / "state.txt")

def validated_status():
    status = request("/api/status", timeout=3)
    if not all(k in status for k in ("engine", "memory", "models", "queue", "presets")):
        raise RuntimeError(localization.t("api_unexpected"))
    return status

def ensure_server(folder):
    try:
        return validated_status()
    except urllib.error.URLError:
        pass
    write_state(folder, "starting", localization.t("studio_starting"))
    executable = STUDIO / ".venv/bin/yue2-studio"
    if not executable.exists():
        raise RuntimeError(localization.t("studio_missing"))
    log = ROOT / "studio.log"
    env = dict(os.environ, MLX_ENABLE_TF32="0")
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    with log.open("ab") as out:
        process = subprocess.Popen([str(executable), "--host", "127.0.0.1", "--port", "8765"],
                                   cwd=STUDIO, env=env, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=out, start_new_session=True)
    (ROOT / "studio.pid").write_text(str(process.pid))
    for _ in range(60):
        if (folder / "cancel").exists():
            raise RuntimeError(localization.t("cancelled_before_submit"))
        if process.poll() is not None:
            # Another instance may have arrived concurrently; validate it.
            try:
                return validated_status()
            except Exception:
                raise RuntimeError(localization.t("studio_exited", log=log))
        try:
            return validated_status()
        except urllib.error.URLError:
            time.sleep(1)
    raise RuntimeError(localization.t("studio_timeout", log=log))

def configure(status, budget, low_memory):
    mem = status["memory"]
    if not mem["min_memory_budget_gib"] <= budget <= mem["max_memory_budget_gib"]:
        raise RuntimeError(localization.t("budget_range"))
    if status["queue"].get("running") or status["queue"].get("queued"):
        raise RuntimeError(localization.t("queue_busy"))
    settings = request("/api/settings", "PUT",
                       {"memory_budget_gib": budget, "low_memory": low_memory})
    if settings.get("low_memory") != low_memory or abs(settings.get("memory_budget_gib", 0)-budget) > .01:
        raise RuntimeError(localization.t("settings_unconfirmed"))
    if low_memory == "on" and settings.get("low_memory_effective") is not True:
        raise RuntimeError(localization.t("low_memory_ineffective"))
    return settings

def read_input(folder, key):
    return (folder / (key + ".txt")).read_text(encoding="utf-8").strip()

def upload_audio(path, folder):
    """Stream one user-selected local file to the existing localhost Studio."""
    path = Path(path)
    ext = path.suffix.lower().lstrip(".")
    size = path.stat().st_size
    if ext not in ("mp3", "wav", "flac", "m4a", "ogg", "webm", "mp4") or not 0 < size <= 200 * 1024 * 1024:
        raise ValueError(localization.t("cover_upload_invalid"))
    boundary = uuid.uuid4().hex
    filename = re.sub(r'["\\\x00-\x1f\x7f]', '_', path.name)
    prefix = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
              'Content-Type: application/octet-stream\r\n\r\n').encode("utf-8")
    suffix = f'\r\n--{boundary}--\r\n'.encode()
    def chunks():
        check_cancel(folder)
        yield prefix
        with path.open("rb") as stream:
            remaining = size
            while remaining:
                check_cancel(folder)
                data = stream.read(min(1024 * 1024, remaining))
                if not data:
                    raise OSError(localization.t("cover_upload_invalid"))
                remaining -= len(data)
                yield data
        yield suffix
    req = urllib.request.Request(BASE + "/api/upload", data=chunks(), method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Content-Length": str(len(prefix) + size + len(suffix)),
    })
    try:
        with OPENER.open(req, timeout=120) as response:
            result = json.load(response)
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("error", {}).get("message", str(e))
        except Exception:
            detail = str(e)
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e
    upload_id = result.get("upload_id", "")
    if not isinstance(upload_id, str) or not re.fullmatch(r"[0-9a-f]{32}", upload_id):
        raise RuntimeError(localization.t("cover_upload_response"))
    return upload_id

def source_generation_params(folder, params, options, invalid_key):
    import transcription
    sources = transcription.sources_from_file(folder / "sources.txt")
    if len(sources) != 1:
        raise ValueError(localization.t(invalid_key))
    source = sources[0]
    path = source.path
    check_cancel(folder)
    if source.offset or source.length:
        write_state(folder, "running", localization.t("preparing_audio", index=1, total=1))
        path = folder / "selected_clip.wav"
        transcription.clip_audio(source, path, folder, transcription.env_for(STUDIO), folder / "source_clip.log")
    write_state(folder, "submitting", localization.t("cover_uploading"))
    upload_id = upload_audio(path, folder)
    check_cancel(folder)
    params.pop("cot", None)
    params.update(upload_id=upload_id, **options)
    if not params.get("title"):
        params["title"] = source.path.stem[:200]
    return params

def cover_params(folder, params):
    task, mode = read_input(folder, "cover_task"), read_input(folder, "cover_mode")
    if task not in ("melody-full", "melody-vocal", "full") or mode not in ("cover", "continue") or (mode == "continue" and task == "full"):
        raise ValueError(localization.t("cover_options_invalid"))
    return source_generation_params(folder, params, {"task": task, "mode": mode}, "cover_options_invalid")

def hum_params(folder, params):
    melody = read_input(folder, "hum_melody")
    # Score-based Hum does not require an optional prosody adapter.
    if melody not in ("continue", "hum_only"):
        raise ValueError(localization.t("hum_options_invalid"))
    return source_generation_params(folder, params, {"melody": melody}, "hum_options_invalid")

def download(job_id, folder):
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise RuntimeError(localization.t("invalid_job_id"))
    MEDIA.mkdir(parents=True, exist_ok=True)
    dest = MEDIA / f"YuE2_{job_id}.flac"
    partial = folder / "audio.part"
    try:
        with OPENER.open(BASE + f"/api/songs/{job_id}/audio.flac", timeout=120) as response:
            if response.headers.get_content_type() not in ("audio/flac", "audio/x-flac", "application/octet-stream"):
                raise RuntimeError(localization.t("download_type"))
            with partial.open("wb") as out:
                shutil.copyfileobj(response, out)
        with partial.open("rb") as f:
            if f.read(4) != b"fLaC" or partial.stat().st_size < 42:
                raise RuntimeError(localization.t("invalid_flac"))
        # Move via a temp file on the same volume as the final media.
        temp = dest.with_suffix(".flac.part")
        shutil.copyfile(partial, temp)
        temp.replace(dest)
    finally:
        partial.unlink(missing_ok=True)
    return dest

def final_abc(progress):
    if (progress.get("type") == "abc" and progress.get("partial") is False
            and isinstance(progress.get("text"), str) and progress["text"].strip()):
        return progress["text"]
    return None

def watch_score(job_id, result):
    """Capture the documented complete ABC event; no partial score is accepted."""
    try:
        req = urllib.request.Request(BASE+f"/api/jobs/{job_id}/events",
                                     headers={"Accept":"text/event-stream"})
        with OPENER.open(req, timeout=30) as response:
            if response.headers.get_content_type() != "text/event-stream": return
            event = ""
            for raw in response:
                line=raw.decode("utf-8").rstrip("\r\n")
                if line.startswith("event:"):
                    event=line[6:].strip()
                elif line.startswith("data:"):
                    if event=="done": return
                    if event=="progress":
                        score=final_abc(json.loads(line[5:].strip()))
                        if score:
                            result.put(score); return
    except (OSError, ValueError, RuntimeError):
        # If SSE is unavailable, use the completed artifact instead.
        return

def fetch_score(job_id):
    with OPENER.open(BASE+f"/api/songs/{job_id}/score.abc",timeout=20) as response:
        data=response.read(2_000_001)
    if len(data)>2_000_000: raise RuntimeError(localization.t("abc_too_large"))
    return data.decode("utf-8")

def output_mode(folder):
    p=folder/"output.txt"
    mode=p.read_text().strip() if p.exists() else "audio"
    if mode not in ("audio","midi","both"): raise RuntimeError(localization.t("invalid_output_mode"))
    return mode

def run(folder, action):
    localization.use_folder(folder)
    if action in ("transcribe", "split_stems"):
        try:
            check_cancel(folder)
            if action == "transcribe":
                import transcription
                transcription.run(folder,sys.modules[__name__])
            else:
                _run_split_stems(folder, sys.modules[__name__])
        except Cancelled:
            localization.use_folder(folder)
            write_state(folder, "cancelled", localization.t(
                "transcription_cancelled" if action == "transcribe" else "split_cancelled"))
        return
    if action in ("ums_catalogue", "ums_install"):
        try:
            (ums_catalogue if action == "ums_catalogue" else ums_install_profile)(folder)
        except Cancelled:
            write_state(folder, "cancelled", localization.t("cancelled_before_submit"))
        return
    source_generation = action in ("cover", "hum")
    if source_generation and (folder / "cancel").exists():
        write_state(folder, "cancelled", localization.t("cancelled_before_submit"))
        return
    status = ensure_server(folder)
    if action == "check":
        mem = status["memory"]
        write_state(folder, "checked",
                    localization.t("check_reachable_present" if status["models"]["present"] else "check_reachable_missing"),
                    low=mem.get("low_memory_effective"), budget=mem.get("memory_budget_gib"),
                    version=status.get("version", "?"), fake=status.get("fake", False))
        return
    mode=output_mode(folder)
    if source_generation:
        if mode not in ("audio", "both"):
            raise RuntimeError(localization.t("invalid_output_mode"))
        availability = status.get(action) or {}
        if not availability.get("available"):
            raise RuntimeError(localization.t(f"{action}_unavailable", reason="; ".join(availability.get("reasons") or [])))
    if mode != "audio":
        midi_export.converter()  # Fail before starting a costly job if missing.
    if action == "recover":
        job_id = read_input(folder, "job")
        if not re.fullmatch(r"[0-9a-f]{32}", job_id):
            raise RuntimeError(localization.t("recover_id_format"))
        job = request(f"/api/jobs/{job_id}")["job"]
    else:
        if not status["models"]["present"]:
            raise RuntimeError(localization.t("models_missing"))
        if status.get("fake"):
            raise RuntimeError(localization.t("fake_mode"))
        style, lyrics = read_input(folder, "style"), read_input(folder, "lyrics")
        title = read_input(folder, "title")
        preset = read_input(folder, "preset")
        cot = read_input(folder, "cot") if action == "generate" else "melody"
        budget = float(read_input(folder, "budget"))
        low = read_input(folder, "low")
        if not (style and lyrics and len(style) <= 2000 and len(lyrics) <= 20000 and len(title) <= 200):
            raise RuntimeError(localization.t("generate_required"))
        if preset not in ("fast", "quality") or cot not in ("full", "melody", "off") or low not in ("on", "auto", "off"):
            raise RuntimeError(localization.t("invalid_generation_options"))
        if mode != "audio" and cot=="off":
            raise RuntimeError(localization.t("midi_needs_cot"))
        seed_text = read_input(folder, "seed")
        params = {"style": style, "lyrics": lyrics, "title": title or None, "cot": cot}
        if seed_text:
            seed = int(seed_text)
            if not 0 <= seed < 2**31:
                raise RuntimeError(localization.t("seed_range"))
            params["seed"] = seed
        configure(status, budget, low)
        if (folder / "cancel").exists():
            write_state(folder, "cancelled", localization.t("cancelled_before_submit"))
            return
        if source_generation:
            try:
                params = (cover_params if action == "cover" else hum_params)(folder, params)
            except Cancelled:
                write_state(folder, "cancelled", localization.t("cancelled_before_submit"))
                return
        write_state(folder, "submitting", localization.t("submitting"))
        job = request("/api/jobs", "POST", {"kind": action if source_generation else "create", "preset": preset, "params": params})["job"]
    job_id = job["id"]
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise RuntimeError(localization.t("unsupported_job_id"))
    (folder / "job_id.txt").write_text(job_id)
    cancel_sent = False
    early_stop = False
    exported = None
    score_failure = ""
    score_queue = queue.SimpleQueue()
    # Only cancel jobs this bridge itself submitted in MIDI-only mode.
    early = mode=="midi" and action=="generate"
    if early and job["status"] in ("queued","running"):
        threading.Thread(target=watch_score,args=(job_id,score_queue),daemon=True).start()
    failures = 0
    while True:
        # Pick up a language switch from the UI while this request is active.
        localization.use_folder(folder)
        state = job["status"]
        user_cancel=(folder/"cancel").exists()
        if state == "done":
            if user_cancel and not early_stop:
                write_state(folder,"cancelled",localization.t("import_cancelled_studio_remains"),job=job_id); return
            fields={}
            warnings=[]
            if mode != "midi":
                write_state(folder,"downloading",localization.t("downloading_flac"),job=job_id)
                fields["audio"]=download(job_id,folder)
                fields["seconds"]=(job.get("timing") or {}).get("audio_seconds","")
            if mode != "audio":
                try:
                    if not exported:
                        write_state(folder,"downloading",localization.t("converting_abc"),job=job_id)
                        exported=midi_export.export(fetch_score(job_id),MEDIA,job_id,folder)
                    fields.update(exported)
                except Exception as e:
                    if mode=="midi": raise
                    warnings.append(localization.t("midi_failed", error=str(e)))
            if job.get("truncated"): warnings.append(localization.t("truncated"))
            write_state(folder,"done","; ".join(warnings) or localization.t("export_ready"),job=job_id,**fields)
            return
        if state in ("failed","cancelled"):
            if early_stop and exported:
                write_state(folder,"done",localization.t("midi_ready_early_stop"),job=job_id,**exported)
                return
            if action=="recover" and mode!="audio":
                # Re-export a saved complete ABC from an earlier deliberate early stop.
                saved=MEDIA/f"YuE2_{job_id}.abc"
                manifest=MEDIA/f"YuE2_{job_id}.notes.tsv"
                if saved.exists() and manifest.exists():
                    exported=midi_export.export(saved.read_text(encoding="utf-8"),MEDIA,job_id,folder)
                    write_state(folder,"done",localization.t("recovered_score"),job=job_id,**exported)
                    return
            write_state(folder,state,job.get("error") or localization.state_label(state),job=job_id)
            return
        if state not in ("queued","running"):
            raise RuntimeError(localization.t("unknown_job_status", status=state))
        progress=job.get("progress") or {}
        raw_msg=progress.get("label") or progress.get("message") or progress.get("stage")
        msg=localization.progress_label(raw_msg) if raw_msg else localization.state_label(state)
        total,completed=progress.get("total"),progress.get("completed")
        frac=min(1,max(0,completed/total)) if isinstance(total,(int,float)) and total>0 and isinstance(completed,(int,float)) else -1
        if early and not user_cancel and not exported and not score_failure:
            try:
                score=score_queue.get_nowait()
            except queue.Empty:
                score=final_abc(progress)
            if score:
                try:
                    write_state(folder,"running",localization.t("final_abc_validating"),job=job_id)
                    exported=midi_export.export(score,MEDIA,job_id,folder)
                except Exception as e:
                    score_failure=str(e)
        if early and exported and not user_cancel:
            early_stop=True
        message=(localization.t("midi_saved_stopping") if early_stop else
                 localization.t("cancellation_requested") if user_cancel or cancel_sent else
                 (localization.t("early_abc_unavailable", error=score_failure) if score_failure else msg))
        write_state(folder,state,message,job=job_id,fraction=frac)
        try:
            if (user_cancel or early_stop) and not cancel_sent:
                try:
                    request(f"/api/jobs/{job_id}/cancel","POST")
                except RuntimeError as e:
                    if not str(e).startswith("HTTP 409:"): raise
                cancel_sent=True
            # A little faster polling while awaiting a finished ABC event.
            time.sleep(0.75 if early and not early_stop else 2)
            job=request(f"/api/jobs/{job_id}")["job"]
            failures=0
        except (OSError,RuntimeError,ValueError) as e:
            failures+=1
            if failures>=10:
                raise RuntimeError(localization.t("connection_lost", job_id=job_id, error=str(e))) from e
            write_state(folder,"reconnecting",str(e),job=job_id)
            time.sleep(3)

def new_stem_output(media, source_path):
    """Reserve a fresh export directory, never reusing an earlier run."""
    media = Path(media)
    media.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[\x00-\x1f\x7f]", "_", Path(source_path).stem).strip()
    # Leave room for the prefix and unique suffix even for long UTF-8 names.
    name = name.encode("utf-8")[:120].decode("utf-8", "ignore") or "audio"
    return Path(tempfile.mkdtemp(prefix=f"Stems_{name}_", dir=media))


def _run_split_stems(folder, bridge):
    """Separate a mix into stems and write results to state.txt for the UI."""
    localization.use_folder(folder)
    source = None
    if (folder / "sources.txt").is_file():
        import transcription
        sources = transcription.sources_from_file(folder / "sources.txt")
        if len(sources) != 1:
            raise ValueError(localization.t("choose_one_for_split"))
        source = sources[0]
        if source.length <= 0:
            raise ValueError(localization.t("invalid_crop", name=source.name))
        source_path = str(source.path)
    else:
        source_path = (folder / "source.txt").read_text(encoding="utf-8").strip()
    if not source_path:
        raise RuntimeError(localization.t("split_no_source"))
    if not Path(source_path).is_file():
        raise RuntimeError(localization.t("audio_missing"))
    model_id = (folder / "model.txt").read_text(encoding="utf-8").strip() or "htdemucs"
    if model_id not in stem_separation.MODELS:
        raise RuntimeError(localization.t("invalid_split_model"))
    try:
        n_stems = int((folder / "n_stems.txt").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        n_stems = stem_separation.default_stems_for(model_id)
    if n_stems not in (2, 4, 6):
        n_stems = stem_separation.default_stems_for(model_id)
    two_stems_target = (folder / "two_stems.txt").read_text(encoding="utf-8").strip() or "vocals"
    try:
        segment = int((folder / "segment.txt").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        segment = 7
    env = dict(os.environ, MLX_ENABLE_TF32="0", HF_HUB_OFFLINE="1",
               HF_HUB_CACHE=str(bridge.STUDIO / "models" / "hf-cache"))
    sep_bin = str(ROOT / "separation" / "bin")
    env["PATH"] = sep_bin + ":/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    env = stem_separation.separator_environment(env, bridge.ROOT)
    output = new_stem_output(bridge.MEDIA, source_path)
    try:
        separator_input = source_path
        if source is not None:
            bridge.write_state(folder, "running", localization.t("preparing_audio", index=1, total=1))
            clip = folder / "selected_clip.wav"
            transcription.clip_audio(source, clip, folder, env, folder / "source_clip.log")
            check_cancel(folder)
            separator_input = str(clip)
        stems = stem_separation.separate_mix(
            separator_input, output, model_id, n_stems, two_stems_target, segment, env, folder, bridge)
        check_cancel(folder)
    except Cancelled:
        localization.use_folder(folder)
        bridge.write_state(folder, "cancelled", localization.t("split_cancelled"), export_dir=str(output))
        return
    written = "; ".join(f"{n}={p}" for n, p in stems.items())
    bridge.write_state(folder, "done", localization.t("split_done", stems=written),
                       export_dir=str(output), stems_json=json.dumps({n: str(p) for n, p in stems.items()}))


def main():
    folder, action = Path(sys.argv[1]), sys.argv[2]
    localization.use_folder(folder)
    try:
        if action not in ("check", "generate", "cover", "hum", "recover", "transcribe", "split_stems", "ums_catalogue", "ums_install"):
            raise RuntimeError(localization.t("unsupported_operation"))
        ROOT.mkdir(parents=True, exist_ok=True)
        with (ROOT / "bridge.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError(localization.t("bridge_busy"))
            run(folder, action)
    except Exception as e:
        jid = folder / "job_id.txt"
        write_state(folder, "error", str(e), job=jid.read_text() if jid.exists() else "")
        raise

if __name__ == "__main__":
    main()
