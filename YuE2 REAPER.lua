-- YuE2 REAPER MLX | independent ReaScript front end, no bundled model.
local r = reaper
if not r.ImGui_GetBuiltinPath then
  r.MB('Install ReaImGui via ReaPack and restart REAPER.', 'YuE2 REAPER', 0)
  return
end
local ok, I = pcall(function()
  return dofile(r.ImGui_GetBuiltinPath() .. '/imgui.lua')('0.9.3')
end)
if not ok then r.MB(tostring(I), 'ReaImGui unavailable', 0); return end

local home = os.getenv('HOME')
local root = home .. '/Library/Application Support/YuE2 REAPER'
local media = home .. '/Music/YuE2 REAPER'
local python = root .. '/Studio/.venv/bin/python'
local bridge = root .. '/bridge.py'
local function quote(s) return "'" .. s:gsub("'", "'\\''") .. "'" end
local function exists(path)
  local f = io.open(path, 'rb'); if f then f:close(); return true end
  return false
end
local okLoc, loc = pcall(dofile, root .. '/localization.lua')
if not okLoc then r.MB('Localization module missing. Run Update.command.', 'YuE2 REAPER', 0); return end
local lang = loc.load(r.GetExtState('YuE2 REAPER MLX', 'language'))
local languageIndex = loc.index(lang)
local languageNames = {}
for i, language in ipairs(loc.languages) do languageNames[i] = language.name end
local function T(key, vars) return loc.t(lang, key, vars) end
local function local_message(key, vars) return {key = key, vars = vars} end
if not exists(python) or not exists(bridge) then
  r.MB(T('err_install_first'), T('err_title'), 0); return
end

local function put(path, value)
  local f, e = io.open(path, 'wb'); if not f then error(e) end
  f:write(tostring(value)); f:close()
end
local function get(path)
  local f = io.open(path, 'rb'); if not f then return nil end
  local s = f:read('*a'); f:close(); return s
end

local saved_settings={}
local function load_setting(key, default)
  local v = r.GetExtState('YuE2 REAPER MLX', key)
  if v == '' or v == nil then v=default end
  saved_settings[key]=v
  return v
end

local function save_setting(key, value)
  value=tostring(value)
  if saved_settings[key]==value then return end
  r.SetExtState('YuE2 REAPER MLX', key, value, true)
  saved_settings[key]=value
end
local function load_int(key, default, minimum, maximum)
  local value=tonumber(load_setting(key,tostring(default)))
  if not value or value%1~=0 or value<minimum or value>maximum then return default end
  return value
end

-- Native ReaImGui colors (RRGGBBAA). All themes keep readable foregrounds
-- and use an accent for the primary action, sliders and selected controls.
local themes={
  {name='Midnight Cyan',bg=0x0B121AFF,panel=0x121E2AFF,frame=0x182634FF,border=0x304657FF,hover=0x254358FF,accent=0x36B9D9FF,action=0x166A9FFF,active=0x207DABFF,text=0xE9F3FAFF,muted=0x9AAEBDFF},
  {name='Graphite',bg=0x171A1FFF,panel=0x21262DFF,frame=0x282E37FF,border=0x414A56FF,hover=0x3B4B60FF,accent=0x80B6F5FF,action=0x395D91FF,active=0x456FAAFF,text=0xEDF1F5FF,muted=0xAAB4C2FF},
  {name='Amethyst',bg=0x171424FF,panel=0x211B31FF,frame=0x2C2441FF,border=0x4C3E68FF,hover=0x44355FFF,accent=0xBF9AFFFF,action=0x6B479DFF,active=0x8159B8FF,text=0xF3EBFFFF,muted=0xC1AFD6FF},
}
local themeIndex=load_int('theme',1,1,#themes)
local themeNames={}
for i,t in ipairs(themes) do themeNames[i]=t.name end
local function push_colors(context,colors)
  local count=0
  for key,color in pairs(colors) do
    local id=rawget(I,'Col_'..key)
    if type(id)=='number' and rawget(I,'PushStyleColor') then
      I.PushStyleColor(context,id,color); count=count+1
    end
  end
  return count
end

local okPresets, categories = pcall(dofile, root .. '/presets.lua')
if not okPresets then r.MB(T('err_presets_missing'), T('err_title'), 0); return end
local category=1
local presets=categories[category].items
local output=1
local outputKeys={'midi','audio','both'}
local ctx = I.CreateContext('YuE2 REAPER MLX')
local function apply_theme()
  local t=themes[themeIndex]
  return push_colors(ctx,{
    Text=t.text,TextDisabled=t.muted,WindowBg=t.bg,ChildBg=t.bg,PopupBg=t.panel,
    Border=t.border,BorderShadow=0x00000000,FrameBg=t.frame,FrameBgHovered=t.hover,FrameBgActive=t.hover,
    TitleBg=t.panel,TitleBgActive=t.panel,TitleBgCollapsed=t.bg,
    Button=t.frame,ButtonHovered=t.hover,ButtonActive=t.active,
    Header=t.frame,HeaderHovered=t.hover,HeaderActive=t.active,
    CheckMark=t.accent,SliderGrab=t.accent,SliderGrabActive=t.accent,
    Separator=t.border,SeparatorHovered=t.accent,SeparatorActive=t.accent,TextSelectedBg=t.hover,
    ScrollbarBg=t.bg,ScrollbarGrab=t.border,ScrollbarGrabHovered=t.hover,ScrollbarGrabActive=t.accent,
    ResizeGrip=t.border,ResizeGripHovered=t.accent,ResizeGripActive=t.accent,PlotHistogram=t.accent,
  })
end
-- Small, font-independent line icons. Coordinates are normalized to 0..1
-- and rendered inside the same native buttons (no extra hit targets).
local icon_paths={
  power={{.5,.05,.5,.48},{.28,.22,.1,.43,.12,.72,.3,.9,.7,.9,.88,.72,.9,.43,.72,.22}},
  globe={{.5,.05,.79,.14,.95,.5,.79,.86,.5,.95,.21,.86,.05,.5,.21,.14,.5,.05},{.5,.05,.32,.3,.32,.7,.5,.95,.68,.7,.68,.3,.5,.05},{.08,.5,.92,.5}},
  folder={{.08,.83,.08,.2,.4,.2,.48,.34,.92,.34,.92,.83,.08,.83}},
  file={{.22,.06,.62,.06,.83,.27,.83,.94,.22,.94,.22,.06},{.62,.06,.62,.27,.83,.27},{.34,.45,.7,.45},{.34,.62,.7,.62}},
  wave={{.1,.42,.1,.58},{.3,.24,.3,.76},{.5,.05,.5,.95},{.7,.24,.7,.76},{.9,.42,.9,.58}},
  midi={{.08,.18,.92,.18,.92,.82,.08,.82,.08,.18},{.28,.18,.28,.82},{.5,.18,.5,.82},{.72,.18,.72,.82},{.17,.18,.17,.46},{.4,.18,.4,.46},{.62,.18,.62,.46}},
  split={{.06,.5,.35,.5,.55,.22,.9,.22},{.35,.5,.55,.78,.9,.78},{.75,.08,.9,.22,.75,.36},{.75,.64,.9,.78,.75,.92}},
  add={{.5,.12,.5,.88},{.12,.5,.88,.5}},
  clear={{.18,.18,.82,.82},{.82,.18,.18,.82}},
  reset={{.82,.3,.68,.12,.32,.1,.12,.3,.1,.7,.3,.9,.7,.9,.9,.68},{.82,.06,.82,.3,.58,.3}},
  copy={{.12,.28,.12,.93,.72,.93,.72,.28,.12,.28},{.32,.2,.32,.07,.92,.07,.92,.75,.8,.75}},
  alert={{.5,.08,.95,.88,.05,.88,.5,.08},{.5,.34,.5,.61},{.5,.72,.5,.76}},
  stop={{.17,.17,.83,.17,.83,.83,.17,.83,.17,.17}},
  import={{.5,.05,.5,.68},{.23,.41,.5,.68,.77,.41},{.09,.67,.09,.92,.91,.92,.91,.67}},
  export={{.5,.7,.5,.08},{.23,.35,.5,.08,.77,.35},{.09,.67,.09,.92,.91,.92,.91,.67}},
}
local function draw_icons_available()
  return rawget(I,'GetWindowDrawList') and rawget(I,'DrawList_AddLine') and rawget(I,'GetItemRectMin') and rawget(I,'GetItemRectMax')
end
local function icon_color()
  if rawget(I,'GetColor') and rawget(I,'Col_Text') then return I.GetColor(ctx,I.Col_Text) end
  return themes[themeIndex].text
end
local function icon_button(label,kind,width,height)
  local paths=icon_paths[kind]
  if not paths or not draw_icons_available() then return I.Button(ctx,label,width,height) end
  local prefix='     '
  local text=prefix..label
  local centered=rawget(I,'StyleVar_ButtonTextAlign')
  if centered then I.PushStyleVar(ctx,centered,.5,.5) end
  local clicked=I.Button(ctx,text..'###action_'..label,width,height)
  if centered then I.PopStyleVar(ctx,1) end
  local x,y=I.GetItemRectMin(ctx)
  local right,bottom=I.GetItemRectMax(ctx)
  local space=I.CalcTextSize(ctx,prefix)
  local textWidth=I.CalcTextSize(ctx,text)
  local gap,stroke=4,1.4
  local size=math.min(I.GetTextLineHeight(ctx)*.83,space-gap-stroke,bottom-y-4)
  if size>0 and right-x>=size+8 then
    local padding=10
    if rawget(I,'GetStyleVar') and rawget(I,'StyleVar_FramePadding') then
      padding=I.GetStyleVar(ctx,I.StyleVar_FramePadding)
    end
    local textStart=math.max(x+padding,x+(right-x-textWidth)/2)+space
    local maxX=0
    for _,path in ipairs(paths) do
      for i=1,#path,2 do maxX=math.max(maxX,path[i]) end
    end
    -- Measure from the rightmost visible stroke, not the icon's box.
    local left=textStart-gap-maxX*size-stroke/2
    local top=y+(bottom-y-size)/2
    local dl=I.GetWindowDrawList(ctx)
    local color=icon_color()
    for _,path in ipairs(paths) do
      for i=1,#path-3,2 do
        I.DrawList_AddLine(dl,left+path[i]*size,top+path[i+1]*size,left+path[i+2]*size,top+path[i+3]*size,color,stroke)
      end
    end
  end
  return clicked
end
local function primary_button(label,kind)
  local t=themes[themeIndex]
  local stop=kind=='stop'
  local n=push_colors(ctx,{Button=stop and 0xA43E47FF or t.action,ButtonHovered=stop and 0xBC4F59FF or t.active,ButtonActive=stop and 0x85313AFF or t.hover,Text=0xFFFFFFFF})
  local clicked=icon_button(label,kind,-1,36)
  if n>0 then I.PopStyleColor(ctx,n) end
  return clicked
end
local okWrap, wrapModule=pcall(dofile,root..'/prompt_wrap.lua')
if not okWrap then r.MB(T('err_prompt_missing'), T('err_title'),0); return end
local promptField=wrapModule.new(I,r,ctx)
local okTags, sectionTags=pcall(dofile,root..'/section_tags.lua')
if not okTags then r.MB(T('err_section_tags_missing'), T('err_title'),0); return end
local changed
local genre, style, bpm = 1, presets[1].style, presets[1].bpm
local title, lyrics, instrumental = '', '[Intro]\n[Interlude]\n[Solo]\n[Outro]', true
local duration, seed = 60, ''
local quality, cot, low, budget = 1, 1, 1, 8
local qualityKeys = {'fast', 'quality'}
local cotKeys = {'full', 'melody', 'off'}
local lowKeys = {'on', 'auto', 'off'}
local workflowLabelKeys={'wf_create','wf_audio_midi','wf_multitrack','wf_split','wf_stems','wf_cover','wf_hum'}
-- Presentation order is independent of the saved workflow IDs in ExtState.
local workflowOrder={1,6,7,2,3,4,5}
local outputLabelKeys={'out_midi','out_audio','out_both'}
local qualityLabelKeys={'quality_fast','quality_quality'}
local cotLabelKeys={'cot_full','cot_melody','cot_off'}
local lowLabelKeys={'low_on','low_auto','low_off'}
local taskLabelKeys={'task_full','task_melody_chords','task_vocal_melody'}
local auto, folder, state = true, nil, 'idle'
local message = local_message('initial_message')
local function message_text()
  if type(message)=='table' then return T(message.key, message.vars) end
  return message or ''
end
local active, submittedProject, submittedPos, requestedAuto = false, nil, nil, false
local imported, audio, job, fraction, seconds = false, nil, '', -1, ''
local midi, manifest, abc, midiTracks, exportDir, stems, stemsDir = nil, nil, nil, '', nil, nil, nil
local workflow=1
local selectedFiles={}
local task=1
local taskKeys={'full','melody-full','melody-vocal'}
local engine=1
local engineKeys={'sheetsage2','basic_pitch'}
local engineLabelKeys={'engine_sheetsage2','engine_basic_pitch'}
local bp_onset, bp_frame, bp_minlen = 0.5, 0.3, 128
local bp_minf, bp_maxf = '', ''
local bp_melodia, bp_pitchbends, bp_multiplepb, bp_tempo = true, true, false, 120
local split_model=1
local split_models={'htdemucs','htdemucs_ft','htdemucs_6s','mdx_q','mdx_extra_q'}
local split_stems=4
local split_segment=7
local split_two_stems='vocals'
local split_import=true
local split_source_mode=2  -- 1 = selected REAPER item, 2 = audio file
-- Keep the mix-to-MIDI source independent of the stem separator.
local mix_midi_source_mode=2
local coverSource=load_int('cover_source',2,1,2)
local coverMode=load_int('cover_mode',1,1,2)
local coverTask=load_int('cover_task',1,1,3)
local coverOutput=load_int('cover_output',1,1,2)
local coverModeKeys={'cover','continue'}
local coverTaskKeys={'melody-full','melody-vocal','full'}
local coverTaskLabelKeys={'task_melody_chords','task_vocal_melody','task_full'}
local coverOutputKeys={'audio','both'}
local humSource=load_int('hum_source',2,1,2)
local humMelody=load_int('hum_melody',1,1,2)
local humOutput=load_int('hum_output',1,1,2)
local humMelodyKeys={'continue','hum_only'}
local recovery = r.GetExtState('YuE2 REAPER MLX', 'last_job')

-- Load persisted settings
workflow=load_int('workflow',1,1,#workflowLabelKeys)
task=load_int('transcription_task',1,1,#taskKeys)
auto=load_setting('auto_import','true')=='true'
budget=load_int('ram_budget',8,6,12)
output=load_int('output_mode',1,1,#outputKeys)
quality=load_int('generation_quality',1,1,#qualityKeys)
cot=load_int('abc_planning',1,1,#cotKeys)
if output~=2 and cot==3 then cot=1 end
low=load_int('low_memory',1,1,#lowKeys)
category=load_int('genre_family',1,1,#categories)
presets=categories[category].items
genre=load_int('genre_preset',1,1,#presets)
style=presets[genre].style
bpm=load_int('bpm_hint',presets[genre].bpm,40,240)
duration=load_int('duration_hint',60,15,240)
instrumental=load_setting('instrumental','true')=='true'
if not instrumental then lyrics='[Verse]\n\n[Chorus]\n' end
engine = tonumber(load_setting('engine', '1'))
bp_onset = tonumber(load_setting('bp_onset', '0.5'))
bp_frame = tonumber(load_setting('bp_frame', '0.3'))
bp_minlen = tonumber(load_setting('bp_minlen', '128'))
bp_minf = load_setting('bp_minf', '')
bp_maxf = load_setting('bp_maxf', '')
bp_melodia = load_setting('bp_melodia', 'true') == 'true'
bp_pitchbends = load_setting('bp_pitchbends', 'true') == 'true'
bp_multiplepb = load_setting('bp_multiplepb', 'false') == 'true'
bp_tempo = tonumber(load_setting('bp_tempo', '120'))
split_model = tonumber(load_setting('split_model', '1'))
if not split_models[split_model] then split_model=1 end
split_stems = tonumber(load_setting('split_stems', '4'))
split_source_mode = tonumber(load_setting('split_source_mode', '2'))
mix_midi_source_mode = load_setting('mix_midi_source_mode','2')=='1' and 1 or 2
split_segment = load_int('split_segment',7,1,30)
split_two_stems = load_setting('split_two_stems', 'vocals')
split_import = load_setting('split_import', 'true') == 'true'
-- The native UMS catalogue is a snapshot; the legacy MLX backend is independent.
-- Persist a stable engine/model pair, never a transient list index.
local umsSelected=load_setting('ums_selected','mlx')
local umsProfiles={}
local function load_ums_profiles()
  local raw=get(root..'/ums_profiles.tsv')
  local rows={}
  if raw then
    for line in raw:gmatch('[^\r\n]+') do
      local catalogueOnly=line:match('\tcatalogue$')~=nil
      local record=line:gsub('\tcatalogue$','')
      local e,m,f,t,et,v,ready,installable,bytes=record:match(
        '^([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)\t([01])\t([01])\t(-?%d+)$')
      if e and m and f then
        rows[#rows+1]={key=e..'/'..m, family=f, title=t, engine=et, variant=v,
          ready=ready=='1',installable=installable=='1',bytes=tonumber(bytes),catalogueOnly=catalogueOnly}
      end
    end
  end
  umsProfiles=rows
end
load_ums_profiles()

local lastPoll, startTime = 0, 0
local resumedRequest=false
-- Reattach only to our own last unfinished request, not to a new worker.
-- A reopened script cannot safely reuse the old project pointer/cursor.
local pendingRequest=load_setting('pending_request','')
if pendingRequest:match('^%w+$') then
  local candidate=root..'/requests/'..pendingRequest
  if exists(candidate..'/lang.txt') then
    folder, state, message, active=candidate,'starting','',true
    startTime=r.time_precise()
    resumedRequest=true
  end
end
if not resumedRequest then save_setting('pending_request','') end

local function launch(action, inputs)
  if active then return end
  local id = r.genGuid():gsub('[^%w]', '')
  local candidate = root .. '/requests/' .. id
  r.RecursiveCreateDirectory(candidate, 0)
  put(candidate .. '/lang.txt', lang)
  for k,v in pairs(inputs or {}) do put(candidate .. '/' .. k .. '.txt', v) end
  folder, state, message, active = candidate, 'starting', local_message('starting_bridge'), true
  resumedRequest=false
  save_setting('pending_request',id)
  audio, imported, job, fraction, seconds = nil, false, '', -1, ''
  midi, manifest, abc, midiTracks, exportDir = nil, nil, nil, '', nil
  stems, stemsDir = nil, nil
  startTime = r.time_precise()
  submittedProject = r.EnumProjects(-1, '')
  submittedPos = r.GetCursorPositionEx(submittedProject)
  -- The separator has its own import checkbox; capture its value at launch
  -- instead of using the unrelated Audio/MIDI auto-import setting.
  if action=='split_stems' then
    requestedAuto=split_import
  else
    requestedAuto=auto and action~='check' and action~='ums_catalogue' and action~='ums_install'
  end
  local command = quote(python) .. ' ' .. quote(bridge) .. ' ' .. quote(folder) .. ' ' .. quote(action)
  local st = quote(folder..'/state.txt')
  local fallback = 'if ! /usr/bin/grep -Eq "^(state=(done|checked|failed|cancelled|error))$" ' .. st .. ' 2>/dev/null; then printf \'state=error\\nmessage=%s\\n\' ' .. quote(T('bridge_stopped')) .. ' > ' .. st .. '; fi'
  local launched = os.execute('(' .. command .. '; ' .. fallback .. ') > ' .. quote(folder..'/worker.log') .. ' 2>&1 < /dev/null &')
  if not launched then active=false; state='error'; message=local_message('err_launch_worker'); save_setting('pending_request','') end
end

local function do_import_audio(project, pos)
  if not audio or not exists(audio) then message=local_message('err_audio_missing'); return end
  if r.EnumProjects(-1, '') ~= project then message=local_message('err_project_changed_import_here'); return end
  -- Insert into a new track without altering arrangement tempo or playback rate.
  local src = r.PCM_Source_CreateFromFile(audio)
  if not src then message=local_message('err_open_flac'); return end
  local length, qn = r.GetMediaSourceLength(src)
  if not length or length <= 0 or qn then
    r.PCM_Source_Destroy(src); message=local_message('err_invalid_audio_duration'); return
  end
  r.Undo_BeginBlock2(project)
  local index = r.CountTracks(project)
  r.InsertTrackAtIndex(index, true)
  local track = r.GetTrack(project, index)
  if not track then r.PCM_Source_Destroy(src); r.Undo_EndBlock2(project,T('undo_import_flac_failed'),-1); message=local_message('err_create_track'); return end
  local item = r.AddMediaItemToTrack(track)
  local take = item and r.AddTakeToMediaItem(item)
  if not take then
    r.DeleteTrack(track); r.PCM_Source_Destroy(src)
    r.Undo_EndBlock2(project,T('undo_import_flac_failed'),-1)
    message=local_message('err_create_take'); return
  end
  if not r.SetMediaItemTake_Source(take, src) then
    r.DeleteTrack(track); r.PCM_Source_Destroy(src)
    r.Undo_EndBlock2(project,T('undo_import_flac_failed'),-1)
    message=local_message('err_assign_source'); return
  end
  r.GetSetMediaTrackInfo_String(track, 'P_NAME', 'YuE2 | ' .. job:sub(1,8), true)
  r.GetSetMediaItemTakeInfo_String(take, 'P_NAME', 'YuE2 | ' .. job:sub(1,8), true)
  r.SetMediaItemInfo_Value(item, 'D_POSITION', pos)
  r.SetMediaItemInfo_Value(item, 'D_LENGTH', length)
  r.SetMediaItemInfo_Value(item, 'B_LOOPSRC', 0)
  r.SetMediaItemInfo_Value(item, 'C_BEATATTACHMODE', 0)
  r.SetMediaItemTakeInfo_Value(take, 'D_PLAYRATE', 1)
  r.UpdateItemInProject(item)
  r.TrackList_AdjustWindows(false)
  r.UpdateArrange()
  r.Undo_EndBlock2(project, T('undo_import_flac'), -1)
  return true
end

local function read_manifest(path)
  local raw=get(path)
  if not raw then error(T('err_missing_midi_manifest')) end
  local ppq, tracks, current = nil, {}, nil
  local count,controlCount=0,0
  local secondsMode=false
  for line in raw:gmatch('[^\r\n]+') do
    local div=line:match('^PPQ\t(%d+)$')
    if line=='SECONDS' then secondsMode=true; ppq=1
    elseif div then ppq=tonumber(div)
    else
      local name,ending,anchor
      if secondsMode then name,ending,anchor=line:match('^TRACK\t([^\t]+)\t([^\t]+)\t([^\t]+)$')
      else name,ending=line:match('^TRACK\t([^\t]+)\t(%d+)$'); anchor=0 end
      if name then
        current={name=name,ending=tonumber(ending),anchor=tonumber(anchor),notes={},controls={}}
        if not current.ending or current.ending<=0 or not current.anchor then error(T('err_invalid_track_timing')) end
        tracks[#tracks+1]=current
      elseif line:sub(1,2)=='C\t' then
        local at,status,ch,data1,data2=line:match('^C\t([^\t]+)\t(%d+)\t(%d+)\t(%d+)\t(%d+)$')
        at,status,ch,data1,data2=tonumber(at),tonumber(status),tonumber(ch),tonumber(data1),tonumber(data2)
        if not (current and at and at>=0 and at<=current.ending+0.00001 and (status==176 or status==224) and ch and ch<=15 and data1 and data1<=127 and data2 and data2<=127) then
          error(T('err_invalid_control_manifest'))
        end
        current.controls[#current.controls+1]={at,status,ch,data1,data2}
        controlCount=controlCount+1
        if controlCount>1000000 then error(T('err_invalid_midi_manifest')) end
      else
        local st,en,ch,pitch,vel=line:match('^N\t([^\t]+)\t([^\t]+)\t(%d+)\t(%d+)\t(%d+)$')
        st,en,ch,pitch,vel=tonumber(st),tonumber(en),tonumber(ch),tonumber(pitch),tonumber(vel)
        if not (current and st and en and ch and pitch and vel and st>=0 and en>st and en<=current.ending+0.00001 and ch<=15 and pitch<=127 and vel>=1 and vel<=127) then error(T('err_invalid_note_manifest')) end
        current.notes[#current.notes+1]={st,en,ch,pitch,vel}
        count=count+1
      end
    end
  end
  if not ppq or ppq<1 or #tracks<1 or count<1 or count>200000 then error(T('err_invalid_midi_manifest')) end
  return ppq,tracks,secondsMode
end

local function do_import_midi(project,pos)
  local ok, division, tracks, secondsMode=pcall(read_manifest,manifest)
  if not ok then message=tostring(division); return false end
  local created={}
  local qn=r.TimeMap2_timeToQN(project,pos)
  r.Undo_BeginBlock2(project)
  r.PreventUIRefresh(1)
  local success,err=xpcall(function()
    for _,voice in ipairs(tracks) do
      local index=r.CountTracks(project)
      r.InsertTrackAtIndex(index,true)
      local track=r.GetTrack(project,index)
      if not track then error(T('err_cannot_create_midi_track')) end
      created[#created+1]=track
      local name='YuE2 MIDI | '..voice.name
      r.GetSetMediaTrackInfo_String(track,'P_NAME',name,true)
      local baseTime=pos+voice.anchor
      if secondsMode and baseTime<0 then error(T('err_source_anchor')) end
      local item
      if secondsMode then
        item=r.CreateNewMIDIItemInProj(track,baseTime,baseTime+voice.ending,false)
      else
        item=r.CreateNewMIDIItemInProj(track,qn,qn+voice.ending/division,true)
      end
      if not item then error(T('err_cannot_create_midi_item')) end
      local take=r.GetActiveTake(item)
      if not take then error(T('err_cannot_create_midi_take')) end
      r.GetSetMediaItemTakeInfo_String(take,'P_NAME',name,true)
      r.SetMediaItemInfo_Value(item,'B_LOOPSRC',0)
      r.SetMediaItemInfo_Value(item,'C_BEATATTACHMODE',secondsMode and 0 or 1)
      r.MIDI_DisableSort(take)
      for _,n in ipairs(voice.notes) do
        local st,en
        if secondsMode then
          st=r.MIDI_GetPPQPosFromProjTime(take,baseTime+n[1])
          en=r.MIDI_GetPPQPosFromProjTime(take,baseTime+n[2])
        else
          st=r.MIDI_GetPPQPosFromProjQN(take,qn+n[1]/division)
          en=r.MIDI_GetPPQPosFromProjQN(take,qn+n[2]/division)
        end
        if not r.MIDI_InsertNote(take,false,false,st,en,n[3],n[4],n[5],true) then
          error(T('err_cannot_insert_note'))
        end
      end
      for _,event in ipairs(voice.controls) do
        local ppqpos
        if secondsMode then
          ppqpos=r.MIDI_GetPPQPosFromProjTime(take,baseTime+event[1])
        else
          ppqpos=r.MIDI_GetPPQPosFromProjQN(take,qn+event[1]/division)
        end
        if not r.MIDI_InsertCC(take,false,false,ppqpos,event[2],event[3],event[4],event[5]) then
          error(T('err_cannot_insert_control'))
        end
      end
      r.MIDI_Sort(take)
      r.UpdateItemInProject(item)
    end
  end,debug.traceback)
  if not success then
    for i=#created,1,-1 do r.DeleteTrack(created[i]) end
  end
  r.PreventUIRefresh(-1)
  r.TrackList_AdjustWindows(false)
  r.UpdateArrange()
  r.Undo_EndBlock2(project,success and T('undo_import_midi') or T('undo_import_midi_failed'),-1)
  if not success then message=tostring(err); return false end
  return true
end

local function do_import(project,pos)
  if r.EnumProjects(-1,'')~=project then message=local_message('err_project_changed_manual'); return end
  local results={}
  if audio then
    local okAudio=do_import_audio(project,pos)
    results[#results+1]=okAudio and T('flac_imported') or T('audio_error',{message=message_text()})
    imported=imported or okAudio==true
  end
  if manifest then
    local okMidi=do_import_midi(project,pos)
    results[#results+1]=okMidi and T('midi_imported') or T('midi_error',{message=message_text()})
    imported=imported or okMidi==true
  end
  message=table.concat(results,' | ')
end

-- Decode the flat string-to-string object produced by bridge, including
-- escaped path characters and non-ASCII filenames (json.dumps defaults to ASCII).
local function json_decode(s)
  local result, i = {}, 1
  local function invalid() error(T('err_invalid_midi_manifest')) end
  if type(s)~='string' then invalid() end
  local function whitespace() i=(s:find('%S',i) or #s+1) end
  local function consume(c)
    whitespace()
    if s:sub(i,i)~=c then invalid() end
    i=i+1
  end
  local escapes={['"']='"',['\\']='\\',['/']='/',b='\b',f='\f',n='\n',r='\r',t='\t'}
  local function codepoint()
    local hex=s:sub(i,i+3)
    if #hex~=4 or not hex:match('^%x%x%x%x$') then invalid() end
    i=i+4
    return tonumber(hex,16)
  end
  local function read_string()
    consume('"')
    local parts={}
    while i<=#s do
      local c=s:sub(i,i); i=i+1
      if c=='"' then return table.concat(parts) end
      if c=='\\' then
        local esc=s:sub(i,i); i=i+1
        if esc=='u' then
          local value=codepoint()
          if value>=0xD800 and value<=0xDBFF then
            if s:sub(i,i+1)~='\\u' then invalid() end
            i=i+2
            local low=codepoint()
            if low<0xDC00 or low>0xDFFF then invalid() end
            value=0x10000+(value-0xD800)*0x400+low-0xDC00
          elseif value>=0xDC00 and value<=0xDFFF then invalid() end
          parts[#parts+1]=utf8.char(value)
        elseif escapes[esc] then parts[#parts+1]=escapes[esc]
        else invalid() end
      else
        if c:byte()<32 then invalid() end
        parts[#parts+1]=c
      end
    end
    invalid()
  end
  consume('{'); whitespace()
  if s:sub(i,i)~='}' then
    while true do
      local key=read_string()
      consume(':')
      result[key]=read_string()
      whitespace()
      if s:sub(i,i)=='}' then break end
      consume(',')
    end
  end
  consume('}'); whitespace()
  if i<=#s then invalid() end
  return result
end

local function do_import_stems(project,pos)
  if not stems then message=local_message('err_audio_missing'); return end
  if r.EnumProjects(-1,'')~=project then message=local_message('err_project_changed_import_here'); return end
  local ok,stems_table=pcall(function() return json_decode(stems) end)
  if not ok then message=local_message('err_invalid_midi_manifest'); return end
  r.Undo_BeginBlock2(project)
  r.PreventUIRefresh(1)
  local created={}
  local success,err=xpcall(function()
    for stem_name,stem_path in pairs(stems_table) do
      local src=r.PCM_Source_CreateFromFile(stem_path)
      if not src then error('Cannot open '..stem_name) end
      local length,qn=r.GetMediaSourceLength(src)
      if not length or length<=0 then r.PCM_Source_Destroy(src); error('Invalid length '..stem_name) end
      local index=r.CountTracks(project)
      r.InsertTrackAtIndex(index,true)
      local track=r.GetTrack(project,index)
      if not track then r.PCM_Source_Destroy(src); error('Cannot create track '..stem_name) end
      created[#created+1]=track
      r.GetSetMediaTrackInfo_String(track,'P_NAME','YuE2 Stem | '..stem_name,true)
      local item=r.AddMediaItemToTrack(track)
      local take=item and r.AddTakeToMediaItem(item)
      if not take then r.DeleteTrack(track); r.PCM_Source_Destroy(src); error('Cannot create take '..stem_name) end
      if not r.SetMediaItemTake_Source(take,src) then
        r.DeleteTrack(track); r.PCM_Source_Destroy(src); error('Cannot assign source '..stem_name)
      end
      r.GetSetMediaItemTakeInfo_String(take,'P_NAME','YuE2 Stem | '..stem_name,true)
      r.SetMediaItemInfo_Value(item,'D_POSITION',pos)
      r.SetMediaItemInfo_Value(item,'D_LENGTH',length)
      r.SetMediaItemInfo_Value(item,'B_LOOPSRC',0)
      r.SetMediaItemInfo_Value(item,'C_BEATATTACHMODE',0)
      r.SetMediaItemTakeInfo_Value(take,'D_PLAYRATE',1)
      r.UpdateItemInProject(item)
    end
  end,debug.traceback)
  if not success then
    for i=#created,1,-1 do r.DeleteTrack(created[i]) end
  end
  r.PreventUIRefresh(-1)
  r.TrackList_AdjustWindows(false)
  r.UpdateArrange()
  r.Undo_EndBlock2(project,success and 'Import YuE2 stems' or 'YuE2 stem import failed',-1)
  if not success then message=tostring(err); return false end
  imported=true
  message=local_message('stems_imported')
  return true
end

local function poll()
  local now = r.time_precise()
  if not active or now-lastPoll < .4 then return end
  lastPoll=now
  local raw = get(folder .. '/state.txt')
  if not raw then
    if now-startTime > 90 then active=false; state='error'; message=local_message('err_no_bridge_response'); save_setting('pending_request','') end
    return
  end
  local values={}
  for line in raw:gmatch('[^\r\n]+') do
    local k,v = line:match('^([^=]+)=(.*)$')
    if k then values[k]=v end
  end
  state, message = values.state or 'starting', values.message or ''
  fraction=tonumber(values.fraction) or -1
  if values.job and values.job ~= '' then
    job=values.job; recovery=job
    r.SetExtState('YuE2 REAPER MLX', 'last_job', job, true)
  end
  if state=='checked' then
    local low = values.low and loc.bool(lang, values.low) or '?'
    message=message .. T('checked_suffix',{low=low, budget=values.budget or '?', api=values.version or '?'})
    if values.fake=='True' then message=message .. T('fake_suffix') end
  end
  if values.ums_catalogue=='1' then load_ums_profiles() end
  if state=='done' then
    audio, seconds=values.audio, values.seconds or ''
    midi, manifest, abc, midiTracks,exportDir=values.midi, values.notes, values.abc, values.tracks or '',values.export_dir
    active=false
    -- The worker may finish just as Cancel is pressed. Keep completed files
    -- available for manual import, but never auto-import after user cancellation.
    if exists(folder..'/cancel') then requestedAuto=false end
    if values.stems_json and values.stems_json~='' then
      stems=values.stems_json; stemsDir=values.export_dir
      if requestedAuto then
        if r.EnumProjects(-1,'')==submittedProject then
          local resultMessage=message_text()
          do_import_stems(submittedProject,submittedPos)
          message=message_text()..' | '..resultMessage
        else
          message=local_message('err_export_project_changed')
        end
      end
    elseif requestedAuto and r.EnumProjects(-1, '')==submittedProject then
      local resultMessage=message_text()
      do_import(submittedProject, submittedPos)
      message=message_text()..' | '..resultMessage
    elseif requestedAuto then message=local_message('err_export_project_changed') end
  elseif state=='error' or state=='failed' or state=='cancelled' or state=='checked' then active=false end
  if not active then save_setting('pending_request','') end
end

-- One font for select labels AND the select text itself, so both render at
-- the same size: the base UI font size (labels are no longer enlarged).
-- Created lazily once; all labeled controls use the same font and padding.
local selectLabelFont
local function ensure_select_font()
  if not selectLabelFont then
    pcall(function()
      local f = I.CreateFont('sans-serif', I.GetFontSize(ctx))
      if f then I.Attach(ctx, f); selectLabelFont = f end
    end)
  end
end
local function select_label(text)
  ensure_select_font()
  local n=push_colors(ctx,{Text=themes[themeIndex].muted})
  if selectLabelFont and pcall(function() I.PushFont(ctx, selectLabelFont) end) then
    if rawget(I,'AlignTextToFramePadding') then I.AlignTextToFramePadding(ctx) end
    I.TextWrapped(ctx, text)
    pcall(function() I.PopFont(ctx) end)
  else
    if rawget(I,'AlignTextToFramePadding') then I.AlignTextToFramePadding(ctx) end
    I.TextWrapped(ctx, text)
  end
  if n>0 then I.PopStyleColor(ctx,n) end
end
local function combo_font_push()
  if not selectLabelFont then return false end
  return pcall(function() I.PushFont(ctx, selectLabelFont) end)
end
local function combo_font_pop(pushed)
  if pushed then pcall(function() I.PopFont(ctx) end) end
end
local function combo_pad_push()
  return pcall(function() I.PushStyleVar(ctx, I.StyleVar_FramePadding, 10, 5) end)
end
local function combo_pad_pop(pushed)
  if pushed then pcall(function() I.PopStyleVar(ctx, 1) end) end
end

local function full_width()
  if rawget(I,'SetNextItemWidth') then I.SetNextItemWidth(ctx,-1) end
end

-- Responsive native tables. At narrow widths fall back to stacked fields;
-- no fixed screen coordinates or custom hit-testing are needed.
local function layout(id,maxColumns,minWidth,draw,weights)
  local available=I.GetContentRegionAvail(ctx) or 0
  local columns=math.max(1,math.min(maxColumns,#draw,math.floor(available/minWidth)))
  if maxColumns==4 and columns==3 then columns=2 end
  if columns==1 or not rawget(I,'BeginTable') then
    for _,fn in ipairs(draw) do fn() end
    return true
  end
  if not I.BeginTable(ctx,'##'..id,columns,rawget(I,'TableFlags_SizingStretchSame') or 0) then return false end
  local ok,err=xpcall(function()
    if weights and columns==#weights and rawget(I,'TableSetupColumn') then
      for index,weight in ipairs(weights) do
        I.TableSetupColumn(ctx,'##col'..index,rawget(I,'TableColumnFlags_WidthStretch') or 0,weight)
      end
    end
    for _,fn in ipairs(draw) do I.TableNextColumn(ctx); fn() end
  end,debug.traceback)
  I.EndTable(ctx)
  if not ok then error(err) end
  return true
end

local function labeled_slider(label,value,minimum,maximum)
  select_label(label)
  local pad,font=combo_pad_push(),combo_font_push()
  full_width()
  local edited,result=I.SliderInt(ctx,'##'..label,value,minimum,maximum)
  combo_font_pop(font); combo_pad_pop(pad)
  return edited,result
end
local function labeled_input(label,value)
  select_label(label)
  local pad,font=combo_pad_push(),combo_font_push()
  full_width()
  local edited,result=I.InputText(ctx,'##'..label,value)
  combo_font_pop(font); combo_pad_pop(pad)
  return edited,result
end

-- ReaImGui's native combo popups can appear detached from their fields on
-- macOS multi-viewport windows. Position an ordinary popup explicitly using
-- the rendered button's screen rectangle; this also works inside tables.
local function anchored_select(id,options,selected)
  local popup='##options_'..id
  local preview=options[selected] or options[1] or ''
  local vectorArrow=draw_icons_available()
  if vectorArrow then
    local limit=math.max(0,I.GetContentRegionAvail(ctx)-36)
    if I.CalcTextSize(ctx,preview)>limit then
      while #preview>0 and I.CalcTextSize(ctx,preview..'…')>limit do
        local last=utf8.offset(preview,-1)
        preview=last and preview:sub(1,last-1) or ''
      end
      preview=preview..'…'
    end
  else preview=preview..'  ▾' end
  local leftAlign=false
  if rawget(I,'StyleVar_ButtonTextAlign') then
    I.PushStyleVar(ctx,I.StyleVar_ButtonTextAlign,0,0.5); leftAlign=true
  end
  local fieldHeight=rawget(I,'GetFrameHeight') and I.GetFrameHeight(ctx) or 0
  local clicked=I.Button(ctx,preview..'###select_'..id,-1,fieldHeight)
  if leftAlign then I.PopStyleVar(ctx,1) end
  local x,y=I.GetItemRectMin(ctx)
  local right,bottom=I.GetItemRectMax(ctx)
  if vectorArrow and right-x>=22 then
    local dl=I.GetWindowDrawList(ctx)
    local cx,cy=right-13,(y+bottom)/2
    local color=icon_color()
    I.DrawList_AddLine(dl,cx-4,cy-2,cx,cy+2,color,1.5)
    I.DrawList_AddLine(dl,cx,cy+2,cx+4,cy-2,color,1.5)
  end
  if clicked then I.OpenPopup(ctx,popup) end
  if not I.IsPopupOpen(ctx,popup) then return selected end

  local width=math.max(1,right-x)
  for _,option in ipairs(options) do
    width=math.max(width,I.CalcTextSize(ctx,option)+32)
  end
  local rowHeight=I.GetTextLineHeightWithSpacing(ctx)
  local height=math.min(#options,8)*rowHeight+22
  local popupY=bottom+2
  local viewport=I.GetWindowViewport(ctx)
  if viewport then
    local vx,vy=I.Viewport_GetWorkPos(viewport)
    local vw,vh=I.Viewport_GetWorkSize(viewport)
    if vw>0 and vh>0 then
      width=math.min(width,vw)
      x=math.max(vx,math.min(x,vx+vw-width))
      local below=math.max(0,vy+vh-bottom-2)
      local above=math.max(0,y-vy-2)
      if height>below and above>below then
        height=math.min(height,above)
        popupY=y-height-2
      else
        height=math.min(height,below)
      end
      height=math.max(1,height)
    end
  end
  I.SetNextWindowPos(ctx,x,popupY,I.Cond_Always)
  I.SetNextWindowSize(ctx,width,height,I.Cond_Always)
  if I.BeginPopup(ctx,popup,rawget(I,'WindowFlags_NoMove') or 0) then
    for index,option in ipairs(options) do
      if I.Selectable(ctx,option,index==selected) then selected=index end
    end
    I.EndPopup(ctx)
  end
  return selected
end

local function combo(label, options, selected, nativeId)
  select_label(label)
  local pad = combo_pad_push()
  local font = combo_font_push()
  full_width()
  if rawget(I,'BeginPopup') and rawget(I,'GetItemRectMin') and rawget(I,'GetWindowViewport') then
    selected=anchored_select(nativeId or label,options,selected)
  elseif nativeId then
    local ignored,index=I.Combo(ctx,'##'..nativeId,selected-1,table.concat(options,'\0')..'\0',#options)
    selected=index+1
  elseif I.BeginCombo(ctx,'##'..label,options[selected]) then
    for i,name in ipairs(options) do
      if I.Selectable(ctx,name,i==selected) then selected=i end
    end
    I.EndCombo(ctx)
  end
  combo_font_pop(font)
  combo_pad_pop(pad)
  return selected
end

local function option_labels(keys)
  local options={}
  for i,key in ipairs(keys) do options[i]=T(key) end
  return options
end

local function safe_field(x)
  if tostring(x):find('[\r\n\t]') then error(T('err_filename_chars')) end
  return tostring(x)
end

local function source_line(name,path,offset,length,anchor)
  return table.concat({safe_field(name),safe_field(path),string.format('%.9f',offset),string.format('%.9f',length),string.format('%.9f',anchor)},'\t')
end

local function selected_sources(single)
  local project=r.EnumProjects(-1,'')
  local cursor=r.GetCursorPositionEx(project)
  local n=r.CountSelectedMediaItems(project)
  if single and n~=1 then error(T('err_split_no_item')) end
  if n<1 or n>24 then error(T('err_select_items')) end
  local lines={}
  for i=0,n-1 do
    local item=r.GetSelectedMediaItem(project,i)
    local take=r.GetActiveTake(item)
    if not take or r.TakeIsMIDI(take) then error(T('err_select_audio_items')) end
    local src=r.GetMediaItemTake_Source(take)
    if not src or r.GetMediaSourceParent(src) then error(T('err_section_source')) end
    local path=r.GetMediaSourceFileName(src)
    local offset=r.GetMediaItemTakeInfo_Value(take,'D_STARTOFFS')
    local rate=r.GetMediaItemTakeInfo_Value(take,'D_PLAYRATE')
    local pitch=r.GetMediaItemTakeInfo_Value(take,'D_PITCH')
    local channel=r.GetMediaItemTakeInfo_Value(take,'I_CHANMODE')
    local len=r.GetMediaItemInfo_Value(item,'D_LENGTH')
    local pos=r.GetMediaItemInfo_Value(item,'D_POSITION')
    local sourceLen,isQN=r.GetMediaSourceLength(src)
    if not path or path=='' or isQN or offset<0 or len<=0 or offset+len>sourceLen+.02 or math.abs(rate-1)>0.0001 or math.abs(pitch)>0.0001 or channel~=0 or r.GetTakeNumStretchMarkers(take)>0 then
      error(T('err_edited_source'))
    end
    local name=r.GetTakeName(take)
    lines[#lines+1]=source_line(name,path,offset,len,pos-cursor)
  end
  return table.concat(lines,'\n')
end

local function split_stems_controls()
  I.TextWrapped(ctx,T('hint_split_stems'))
  local sourceModes={T('split_source_item'),T('split_source_file')}
  split_source_mode=combo(T('split_source'),sourceModes,split_source_mode,'split_source')
  if split_source_mode==1 then
    -- Режим: выбранный элемент в REAPER
    I.TextWrapped(ctx,T('hint_split_source_item'))
    local n=r.CountSelectedMediaItems(0)
    I.Text(ctx,T('selected_audio_items',{count=n}))
    if n==1 then
      local item=r.GetSelectedMediaItem(0,0)
      local take=r.GetActiveTake(item)
      local src=take and r.GetMediaItemTake_Source(take)
      local p=src and r.GetMediaSourceFileName(src)
      I.TextWrapped(ctx,p or '(no audio source)')
    else
      I.TextWrapped(ctx,'—')
    end
  else
    -- Режим: аудиофайл через диалог
    if icon_button(T('choose_audio_file'),'folder') then
      local yes,p=r.GetUserFileNameForRead('',T('select_audio_file'),'')
      if yes and p~='' then selectedFiles={p} end
    end
    I.SameLine(ctx)
    if icon_button(T('clear_files'),'clear') then selectedFiles={} end
    for i,p in ipairs(selectedFiles) do I.TextWrapped(ctx,tostring(i)..'. '..p) end
  end
  I.Separator(ctx)
  layout('stem_options',3,175,{
    function()
      split_model=combo(T('split_model'),split_models,split_model,'split_model')
    end,
    function()
      local six=split_models[split_model]=='htdemucs_6s'
      local split_stems_keys={2,six and 6 or 4}
      if split_stems~=2 then split_stems=split_stems_keys[2] end
      local n_stems_opts={}
      for _,n in ipairs(split_stems_keys) do n_stems_opts[#n_stems_opts+1]=tostring(n) end
      local split_stems_pos=split_stems==2 and 1 or 2
      split_stems_pos=combo(T('split_stems'),n_stems_opts,split_stems_pos,'split_stems')
      split_stems=split_stems_keys[split_stems_pos]
    end,
    function()
      local max_segment=split_models[split_model]:match('^htdemucs') and 7 or 30
      split_segment=math.min(split_segment,max_segment)
      changed,split_segment=labeled_slider(T('split_segment'),split_segment,1,max_segment)
    end,
  })
  I.TextWrapped(ctx,T('hint_split_segment'))
  if split_stems==2 then
    local two_opts={'vocals','drums','bass','other'}
    if split_models[split_model]=='htdemucs_6s' then two_opts[#two_opts+1]='piano'; two_opts[#two_opts+1]='guitar' end
    local two_labels={}
    for _,v in ipairs(two_opts) do two_labels[#two_labels+1]=v..' + no_'..v end
    local known=false
    for _,v in ipairs(two_opts) do if v==split_two_stems then known=true; break end end
    if not known then split_two_stems='vocals' end
    local two_pos=1
    for i,v in ipairs(two_opts) do
      if v==split_two_stems then two_pos=i; break end
    end
    two_pos=combo(T('split_two_stems'),two_labels,two_pos,'split_two_stems')
    split_two_stems=two_opts[two_pos]
  end
  changed,split_import=I.Checkbox(ctx,T('split_import'),split_import)
  I.Separator(ctx)
  return function()
    local ok,err=pcall(function()
      local inputs={model=split_models[split_model],n_stems=tostring(split_stems),
        segment=tostring(split_segment),two_stems=split_two_stems}
      if split_source_mode==1 then
        inputs.sources=selected_sources(true)
      else
        if #selectedFiles~=1 then error(T('err_choose_one_file')) end
        inputs.source=selectedFiles[1]
        if not inputs.source or inputs.source=='' then error(T('err_split_no_source')) end
      end
      launch('split_stems',inputs)
    end)
    if not ok then message=local_message('err_validation',{message=tostring(err)}) end
  end
end

local function transcribe_controls()
  local is_split=workflow==4
  local options={}
  if is_split then
    options[#options+1]=function()
      local source_modes={T('split_source_item'),T('split_source_file')}
      mix_midi_source_mode=combo(T('split_source'),source_modes,mix_midi_source_mode)
    end
  end
  options[#options+1]=function() task=combo(T('transcription_task'),option_labels(taskLabelKeys),task) end
  options[#options+1]=function() engine=combo(T('transcription_engine'),option_labels(engineLabelKeys),engine) end
  options[#options+1]=function() changed,budget=labeled_slider(T('ram_budget'),budget,6,12) end
  layout('transcribe_options',is_split and 4 or 3,175,options)
  local use_items=is_split and mix_midi_source_mode==1
  if engine==2 then
    I.TextWrapped(ctx,T('hint_transcription_engine'))
    layout('pitch_thresholds',3,175,{
      function() changed,bp_onset=labeled_slider(T('bp_onset_threshold'),math.floor(bp_onset*100),0,100); bp_onset=bp_onset/100 end,
      function() changed,bp_frame=labeled_slider(T('bp_frame_threshold'),math.floor(bp_frame*100),0,100); bp_frame=bp_frame/100 end,
      function() changed,bp_minlen=labeled_slider(T('bp_min_note_length'),bp_minlen,50,500) end,
    })
    layout('pitch_limits',3,175,{
      function() changed,bp_minf=labeled_input(T('bp_min_freq'),bp_minf) end,
      function() changed,bp_maxf=labeled_input(T('bp_max_freq'),bp_maxf) end,
      function() changed,bp_tempo=labeled_slider(T('bp_midi_tempo'),bp_tempo,60,200) end,
    })
    changed,bp_melodia=I.Checkbox(ctx,T('bp_melodia'),bp_melodia)
    changed,bp_pitchbends=I.Checkbox(ctx,T('bp_pitch_bends'),bp_pitchbends)
    changed,bp_multiplepb=I.Checkbox(ctx,T('bp_multiple_pb'),bp_multiplepb)
  end
  I.TextWrapped(ctx,T('hint_transcribe_offline'))
  if use_items then
    I.TextWrapped(ctx,T('hint_transcribe_items'))
    I.TextWrapped(ctx,T('hint_transcribe_split_item'))
    I.Text(ctx,T('selected_audio_items',{count=r.CountSelectedMediaItems(0)}))
  else
    local multiple_files=workflow==3
    if icon_button(T(multiple_files and 'add_audio_file' or 'choose_audio_file'),multiple_files and 'add' or 'folder') then
      local yes,path=r.GetUserFileNameForRead('',T('select_audio_file'),'')
      if yes and path~='' then
        if not multiple_files then selectedFiles={path}
        elseif #selectedFiles<24 then selectedFiles[#selectedFiles+1]=path end
      end
    end
    I.SameLine(ctx)
    if icon_button(T('clear_files'),'clear') then selectedFiles={} end
    for i,path in ipairs(selectedFiles) do I.TextWrapped(ctx,tostring(i)..'. '..path) end
  end
  if is_split then I.TextWrapped(ctx,T('hint_transcribe_split')) end
  changed,auto=I.Checkbox(ctx,T('auto_import_midi'),auto)
  return function()
    local ok,inputs=pcall(function()
      if use_items then return selected_sources(true) end
      local lines={}
      if #selectedFiles<1 then error(T('err_choose_audio_first')) end
      if workflow~=3 and #selectedFiles~=1 then error(T('err_choose_one_file')) end
      for _,path in ipairs(selectedFiles) do
        local name=path:match('([^/]+)$') or path
        lines[#lines+1]=source_line(name,path,0,0,0)
      end
      return table.concat(lines,'\n')
    end)
    if not ok then message=local_message('err_validation',{message=tostring(inputs)})
    else launch('transcribe',{sources=inputs,task=taskKeys[task],engine=engineKeys[engine],budget=budget,transcribe_mode=is_split and 'split' or 'files',
      bp_onset_threshold=tostring(bp_onset),bp_frame_threshold=tostring(bp_frame),bp_min_note_length_ms=tostring(bp_minlen),
      bp_min_freq=bp_minf,bp_max_freq=bp_maxf,bp_melodia_trick=tostring(bp_melodia),bp_include_pitch_bends=tostring(bp_pitchbends),
      bp_multiple_pitch_bends=tostring(bp_multiplepb),bp_midi_tempo=tostring(bp_tempo)}) end
  end
end

-- Bigger header title via a dedicated font. The script binds ReaImGui API
-- 0.9.3, where the size lives in CreateFont(family, size) and PushFont takes
-- only (ctx, font). The 3-arg PushFont(ctx, nil, size) form is API 0.10+ and
-- raises 'expected 2 arguments maximum' on the 0.9.3 shim. Font creation is
-- attempted exactly once; PopFont always follows a successful PushFont so the
-- font stack stays balanced. Any failure degrades to plain text.
local headerFont, headerFontTried
local function bigTitle(text, size)
  if not headerFontTried then
    headerFontTried = true
    pcall(function()
      local font = I.CreateFont('sans-serif', size)
      if font then I.Attach(ctx, font); headerFont = font end
    end)
  end
  if headerFont and pcall(function() I.PushFont(ctx, headerFont) end) then
    pcall(function() I.TextWrapped(ctx, text) end)
    pcall(function() I.PopFont(ctx) end)
    return
  end
  I.TextWrapped(ctx, text)
end

local function controls()
  local function generation_workflow() return workflow==1 or workflow==6 or workflow==7 end
  local function header_title()
    bigTitle('YuE2 STUDIO / MLX LOCAL  v0.3',22)
    I.TextWrapped(ctx,T('subtitle'))
  end
  local function choose_language()
    local newLanguage=combo(T('language'),languageNames,languageIndex)
    if newLanguage~=languageIndex then
      languageIndex=newLanguage
      lang=loc.languages[languageIndex].code
      r.SetExtState('YuE2 REAPER MLX', 'language', lang, true)
      if active and folder then put(folder..'/lang.txt',lang) end
    end
  end
  local function choose_theme()
    themeIndex=combo(T('theme'),themeNames,themeIndex)
    save_setting('theme',themeIndex)
  end
  if (I.GetContentRegionAvail(ctx) or 0)>=740 then
    layout('header',3,240,{header_title,choose_language,choose_theme},{2,1,1})
  else
    header_title()
    layout('header_preferences',2,135,{choose_language,choose_theme})
  end
  I.Separator(ctx)
  local toolbarWidth=I.GetContentRegionAvail(ctx) or 0
  local toolbarUsed=0
  local function toolbar_button(label,kind,action)
    local display=draw_icons_available() and '     '..label or label
    local measured=(rawget(I,'CalcTextSize') and I.CalcTextSize(ctx,display)) or #display*8
    local width=measured+22
    if toolbarUsed>0 and toolbarUsed+8+width<=toolbarWidth then
      I.SameLine(ctx); toolbarUsed=toolbarUsed+8+width
    else toolbarUsed=width end
    if icon_button(label,kind) then action() end
  end
  if not active then
    toolbar_button(T('check_start_studio'),'power',function() launch('check') end)
    toolbar_button(T('ums_catalogue'),'reset',function() launch('ums_catalogue') end)
  end
  toolbar_button(T('open_studio_browser'),'globe',function() os.execute('/usr/bin/open http://127.0.0.1:8765/ &') end)
  toolbar_button(T('open_tracks_folder'),'folder',function()
    r.RecursiveCreateDirectory(media, 0)
    os.execute('/usr/bin/open ' .. quote(media) .. ' &')
  end)
  if folder then
    toolbar_button(T('open_request_logs'),'file',function() os.execute('/usr/bin/open ' .. quote(folder) .. ' &') end)
  end
  I.Separator(ctx)
  local disabled = active
  if disabled then I.BeginDisabled(ctx) end
  do
    local groups={{id='mlx',title='YuE2 (MLX)',profiles={}}}
    local byFamily={}
    local selectedGroup=1
    for _,profile in ipairs(umsProfiles) do
      local group=byFamily[profile.family]
      if not group then
        group={id=profile.family,title=profile.title,profiles={},index=#groups+1}
        groups[#groups+1]=group; byFamily[profile.family]=group
      end
      group.profiles[#group.profiles+1]=profile
      if profile.key==umsSelected then selectedGroup=group.index end
    end
    if umsSelected~='mlx' and selectedGroup==1 then
      groups[#groups+1]={id='missing',title=T('ums_selection_missing'),profiles={}}
      selectedGroup=#groups
    end
    local function choose_model()
      local names={}
      for i,group in ipairs(groups) do names[i]=group.title end
      local choice=combo(T('ums_model'),names,selectedGroup)
      if choice~=selectedGroup then
        selectedGroup=choice
        local group=groups[choice]
        if group.id=='mlx' then umsSelected='mlx'
        elseif group.profiles[1] then umsSelected=group.profiles[1].key end
        save_setting('ums_selected',umsSelected)
      end
    end
    local function choose_variant()
      local profiles=groups[selectedGroup].profiles
      if #profiles==0 then return end
      local names,selected={},1
      for i,profile in ipairs(profiles) do
        names[i]=profile.engine..' / '..profile.variant
        if profile.key==umsSelected then selected=i end
      end
      local choice=combo(T('ums_variant'),names,selected)
      umsSelected=profiles[choice].key
      save_setting('ums_selected',umsSelected)
    end
    -- Keep the same row geometry even when the legacy model has no variant.
    layout('ums_model_selectors',2,230,{choose_model,choose_variant})
    if umsSelected~='mlx' then
      local profile
      for _,row in ipairs(umsProfiles) do if row.key==umsSelected then profile=row; break end end
      if profile then
        local status=profile.ready and T('ums_installed') or
          (profile.catalogueOnly and T('ums_not_ready') or
          (profile.installable and T('ums_not_installed') or T('ums_unavailable')))
        if not profile.ready and profile.bytes and profile.bytes>=0 then
          status=status..' | '..T('ums_download_size',{size=string.format('%.2f',profile.bytes/1073741824)})
        end
        I.TextWrapped(ctx,status)
        if profile.catalogueOnly then
          I.TextWrapped(ctx,T('ums_classic_pending'))
        end
        if not active and not profile.catalogueOnly and not profile.ready and profile.installable then
          if icon_button(T('ums_download'),'import') then
            local confirmation=T('ums_download_confirm',{model=profile.title,
              variant=profile.engine..' / '..profile.variant})
            if profile.bytes and profile.bytes>=0 then
              confirmation=confirmation..'\n'..T('ums_download_size',{size=string.format('%.2f',profile.bytes/1073741824)})
            end
            if r.MB(confirmation,T('ums_download'),4)==6 then
              local e,m=profile.key:match('^([^/]+)/([^/]+)$')
              if e and m then launch('ums_install',{ums_engine=e,ums_model=m}) end
            end
          end
        end
      end
      I.TextWrapped(ctx,T('ums_generation_pending'))
    elseif #umsProfiles==0 then I.TextWrapped(ctx,T('ums_refresh_hint')) end
  end

  I.Separator(ctx)
  local function choose_workflow()
    local workflows,selected={},1
    for index,id in ipairs(workflowOrder) do
      workflows[index]=T(workflowLabelKeys[id])
      if id==workflow then selected=index end
    end
    local wf=workflowOrder[combo(T('workflow'),workflows,selected)] or workflow
    if wf~=workflow then
      workflow=wf; selectedFiles={}
      promptField:release()
    end
  end
  local function choose_output()
    if workflow==1 then output=combo(T('output_mode'),option_labels(outputLabelKeys),output) end
    if workflow==6 then coverOutput=combo(T('output_mode'),{T('out_audio'),T('out_both')},coverOutput) end
    if workflow==7 then humOutput=combo(T('output_mode'),{T('out_audio'),T('out_both')},humOutput) end
  end
  local function choose_category()
    if not generation_workflow() then return end
    local groups={}
    for i,g in ipairs(categories) do groups[i]=g.name end
    local newcat=combo(T('genre_family'),groups,category)
    if newcat~=category then
      category=newcat; presets=categories[category].items; genre=1
      style=presets[genre].style; bpm=presets[genre].bpm
    end
  end
  local function choose_genre()
    if not generation_workflow() then return end
    local names={}
    for i,p in ipairs(presets) do names[i]=p.name end
    local newgenre=combo(T('genre_preset'),names,genre)
    if newgenre~=genre then genre=newgenre; style=presets[genre].style; bpm=presets[genre].bpm end
  end
  if generation_workflow() then
    layout('create_selectors',4,178,{choose_workflow,choose_output,choose_category,choose_genre})
  else
    choose_workflow()
    if generation_workflow() then layout('create_selectors',3,178,{choose_output,choose_category,choose_genre}) end
  end

  local startAction,actionLabel,actionKind
  if workflow==5 then
    startAction=split_stems_controls()
    actionLabel,actionKind=T('split_workflow'),'split'
  elseif not generation_workflow() then
    startAction=transcribe_controls()
    actionLabel,actionKind=T('transcribe_to_midi'),'midi'
  else
  local isCover=workflow==6
  local isHum=workflow==7
  local isReference=isCover or isHum
  if isReference then
    if isCover then
      layout('cover_options',3,175,{
      function() coverSource=combo(T('split_source'),{T('split_source_item'),T('split_source_file')},coverSource) end,
      function() coverMode=combo(T('cover_melody'),{T('cover_whole'),T('cover_continue')},coverMode) end,
      function()
        if coverMode==2 and coverTask==3 then coverTask=1 end
        local tasks=option_labels(coverTaskLabelKeys)
        coverTask=combo(T('transcription_task'),coverMode==2 and {tasks[1],tasks[2]} or tasks,coverTask)
      end,
      })
    else
      layout('hum_options',2,250,{
        function() humSource=combo(T('split_source'),{T('split_source_item'),T('split_source_file')},humSource) end,
        function() humMelody=combo(T('cover_melody'),{T('hum_continue'),T('hum_whole')},humMelody) end,
      })
    end
    if (isCover and coverSource or humSource)==1 then
      I.Text(ctx,T('selected_audio_items',{count=r.CountSelectedMediaItems(0)}))
      I.TextWrapped(ctx,T('hint_transcribe_items'))
    else
      if icon_button(T('choose_audio_file'),'folder') then
        local yes,path=r.GetUserFileNameForRead('',T('select_audio_file'),'')
        if yes and path~='' then selectedFiles={path} end
      end
      I.SameLine(ctx)
      if icon_button(T('clear_files'),'clear') then selectedFiles={} end
      for _,path in ipairs(selectedFiles) do I.TextWrapped(ctx,path) end
    end
    if isCover then
      I.TextWrapped(ctx,T(coverMode==2 and 'hint_cover_continue' or 'hint_cover_whole'))
    else
      I.TextWrapped(ctx,T('hint_hum_source'))
      I.TextWrapped(ctx,T(humMelody==1 and 'hint_hum_continue' or 'hint_hum_whole'))
    end
    if (isCover and coverOutput or humOutput)==2 then I.TextWrapped(ctx,T('hint_midi_import')) end
  else
    if output==1 then I.TextWrapped(ctx,T('hint_midi_only')) end
    if output~=2 then I.TextWrapped(ctx,T('hint_midi_import')) end
  end
  if icon_button(T('reset_preset'),'reset') then style=presets[genre].style; bpm=presets[genre].bpm end
  I.Separator(ctx)
  changed,title=labeled_input(T('title'),title)
  if isReference then
    -- Each source-based generation mode has its own text section and widget IDs. If the native
    -- table is unavailable, keep both fields accessible in a vertical layout.
    local prefix=isCover and 'cover' or 'hum'
    local fields={
      function()
        select_label(T('cover_style'))
        changed,style=promptField:draw(style,185,'##'..prefix..'_style')
      end,
      function()
        select_label(T('cover_lyrics'))
        changed,lyrics=I.InputTextMultiline(ctx,'##'..prefix..'_lyrics',lyrics,-1,185)
        changed,lyrics=sectionTags.draw(I,ctx,lyrics)
      end,
    }
    if not layout(prefix..'_content',2,315,fields) then
      for _,draw in ipairs(fields) do draw() end
    end
    changed,instrumental=I.Checkbox(ctx,T('instrumental_request'),instrumental)
    if changed and instrumental then lyrics='[Intro]\n[Interlude]\n[Solo]\n[Outro]' end
    if changed and not instrumental then lyrics='[Verse]\n\n[Chorus]\n' end
  else
  layout('create_content',2,315,{
    function()
      select_label(T('style_prompt'))
      changed,style=promptField:draw(style,122)
      changed,bpm=labeled_slider(T('bpm_hint'),bpm,40,240)
      changed,duration=labeled_slider(T('seconds_hint'),duration,15,240)
      I.TextWrapped(ctx,T('hint_bpm_duration'))
      changed,instrumental=I.Checkbox(ctx,T('instrumental_request'),instrumental)
      if changed and instrumental then lyrics='[Intro]\n[Interlude]\n[Solo]\n[Outro]' end
      if changed and not instrumental then lyrics='[Verse]\n\n[Chorus]\n' end
    end,
    function()
      select_label(T('lyrics_sections'))
      changed,lyrics=I.InputTextMultiline(ctx,'##lyrics',lyrics,-1,185)
      changed,lyrics=sectionTags.draw(I,ctx,lyrics)
    end,
  })
  end
  I.Separator(ctx)
  local generationOptions={function() quality=combo(T('generation'),option_labels(qualityLabelKeys),quality) end}
  if not isReference then
    generationOptions[#generationOptions+1]=
    function()
      if output~=2 and cot==3 then cot=1 end
      local cots=option_labels(cotLabelKeys)
      local cotOptions=output==2 and cots or {cots[1],cots[2]}
      cot=combo(T('abc_planning'),cotOptions,cot)
    end
  end
  generationOptions[#generationOptions+1]=function() changed,seed=labeled_input(T('seed'),seed) end
  layout('create_generation',#generationOptions,175,generationOptions)
  I.Separator(ctx)
  layout('create_memory',2,280,{
    function() low=combo(T('low_memory_global'),option_labels(lowLabelKeys),low) end,
    function() changed,budget=labeled_slider(T('ram_budget'),budget,6,12) end,
  })
  I.Separator(ctx)
  I.TextWrapped(ctx,T('hint_recommended'))
  changed,auto=I.Checkbox(ctx,T('auto_import_cursor'),auto)
  actionLabel,actionKind=T(isCover and 'create_cover' or isHum and 'create_hum' or 'generate'),'wave'
  startAction=function()
    if style:match('^%s*$') or lyrics:match('^%s*$') then message=local_message('err_empty_style_lyrics')
    else
      local s=presets[genre].name .. ', ' .. style:gsub('[\r\n\t]',' ')
      if not isReference then s=s .. ', ' .. bpm .. ' BPM, approximately ' .. duration .. ' seconds' end
      if instrumental then s=s .. ', instrumental, no vocals' end
      local inputs={style=s,lyrics=lyrics,title=title,preset=qualityKeys[quality],seed=seed,budget=budget,low=lowKeys[low]}
      if isReference then
        local ok,sources=pcall(function()
          if (isCover and coverSource or humSource)==1 then return selected_sources(true) end
          if #selectedFiles~=1 then error(T('err_choose_one_file')) end
          local path=selectedFiles[1]
          return source_line(path:match('([^/]+)$') or path,path,0,0,0)
        end)
        if not ok then message=local_message('err_validation',{message=tostring(sources)}); return end
        inputs.sources=sources
        if isCover then
          inputs.cover_task,inputs.cover_mode,inputs.output=coverTaskKeys[coverTask],coverModeKeys[coverMode],coverOutputKeys[coverOutput]
          launch('cover',inputs)
        else
          inputs.hum_melody,inputs.output=humMelodyKeys[humMelody],coverOutputKeys[humOutput]
          launch('hum',inputs)
        end
      else
        inputs.output,inputs.cot=outputKeys[output],cotKeys[cot]
        launch('generate',inputs)
      end
    end
  end
  end -- create/transcribe workflow
  -- Persist user settings between sessions
  save_setting('workflow', workflow)
  save_setting('transcription_task', task)
  save_setting('auto_import', auto)
  save_setting('ram_budget', budget)
  save_setting('output_mode', output)
  save_setting('generation_quality', quality)
  save_setting('abc_planning', cot)
  save_setting('low_memory', low)
  save_setting('genre_family', category)
  save_setting('genre_preset', genre)
  save_setting('bpm_hint', bpm)
  save_setting('duration_hint', duration)
  save_setting('instrumental', instrumental)
  save_setting('engine', engine)
  save_setting('bp_onset', bp_onset)
  save_setting('bp_frame', bp_frame)
  save_setting('bp_minlen', bp_minlen)
  save_setting('bp_minf', bp_minf)
  save_setting('bp_maxf', bp_maxf)
  save_setting('bp_melodia', bp_melodia)
  save_setting('bp_pitchbends', bp_pitchbends)
  save_setting('bp_multiplepb', bp_multiplepb)
  save_setting('bp_tempo', bp_tempo)
  save_setting('split_model', split_model)
  save_setting('split_stems', split_stems)
  save_setting('split_source_mode', split_source_mode)
  save_setting('mix_midi_source_mode', mix_midi_source_mode)
  save_setting('split_segment', split_segment)
  save_setting('split_two_stems', split_two_stems)
  save_setting('split_import', split_import)
  save_setting('cover_source',coverSource)
  save_setting('cover_mode',coverMode)
  save_setting('cover_task',coverTask)
  save_setting('cover_output',coverOutput)
  save_setting('hum_source',humSource)
  save_setting('hum_melody',humMelody)
  save_setting('hum_output',humOutput)
  if disabled then I.EndDisabled(ctx) end
  -- One primary action, outside the disabled settings block, for every workflow.
  if active then
    if folder and exists(folder..'/cancel') then
      I.BeginDisabled(ctx)
      primary_button(T('cancelling_button'),'stop')
      I.EndDisabled(ctx)
    elseif primary_button(T('cancel_job'),'stop') then
      put(folder..'/cancel','1')
    end
  elseif primary_button(actionLabel,actionKind) then
    if generation_workflow() and umsSelected~='mlx' then
      message=local_message('ums_generation_pending')
    else startAction() end
  end
  I.Separator(ctx)
  local cancelPending=active and folder and exists(folder..'/cancel')
  local statusText=T('status_line',{state=cancelPending and T('state_cancelling') or loc.state_label(lang,state)})
  local msg=message_text()
  local stageText=fraction>=0 and T('stage_percent',{percent=string.format('%.0f',fraction*100)}) or nil
  I.Text(ctx,statusText)
  I.SameLine(ctx)
  if icon_button(T('copy_status'),'copy') then
    local lines={statusText}
    if stageText then lines[#lines+1]=stageText end
    if job~='' then lines[#lines+1]=T('job_line',{job=job}) end
    if folder then
      local id=folder:match('/([^/]+)$')
      if id then lines[#lines+1]=T('request_line',{id=id}) end
    end
    if msg~='' then lines[#lines+1]=msg end
    I.SetClipboardText(ctx,table.concat(lines,'\n'))
  end
  if msg~='' then
    I.TextWrapped(ctx,msg)
    local isError=state=='error' or state=='failed' or (type(message)=='table' and message.key:match('^err_'))
    if icon_button(T(isError and 'copy_error' or 'copy_message'),'copy') then I.SetClipboardText(ctx,msg) end
  end
  if job~='' then I.TextWrapped(ctx,T('job_line',{job=job})) end
  if stageText then I.ProgressBar(ctx,fraction,-1,0,string.format('%.0f%%',fraction*100)) end
  if resumedRequest and (active or (state=='done' and not imported)) then
    I.TextWrapped(ctx,T('resumed_request'))
  end
  if active then
    if cancelPending then I.TextWrapped(ctx,T('cancellation_wait'))
    elseif not resumedRequest then I.TextWrapped(ctx,T('hint_keep_open')) end
  else
    if state=='done' and folder and exists(folder..'/cancel') then
      I.TextWrapped(ctx,T('finished_after_cancel'))
    end
    if audio or midi or manifest or stems then
      if audio then I.TextWrapped(ctx, T('flac_ready',{seconds=seconds})) end
      if manifest then I.TextWrapped(ctx, T('midi_ready',{tracks=midiTracks})) end
      if stems then I.TextWrapped(ctx, T('split_done',{stems=stems})) end
      if (audio or manifest) and icon_button(T(imported and 'import_another_copy' or 'import_here_now'),'import') then
        local p=r.EnumProjects(-1,''); do_import(p,r.GetCursorPositionEx(p))
      end
      if stems and icon_button(T('import_stems_here'),'import') then
        local p=r.EnumProjects(-1,''); do_import_stems(p,r.GetCursorPositionEx(p))
      end
      I.SameLine(ctx)
      if icon_button(T('show_export'),'folder') then
        if exportDir then os.execute('/usr/bin/open ' .. quote(exportDir) .. ' &')
        elseif stemsDir then os.execute('/usr/bin/open ' .. quote(stemsDir) .. ' &')
        elseif midi or audio then os.execute('/usr/bin/open -R ' .. quote(midi or audio) .. ' &') end
      end
      if abc and icon_button(T('show_abc_file'),'file') then os.execute('/usr/bin/open -R ' .. quote(abc) .. ' &') end
    end
    if generation_workflow() and umsSelected=='mlx' then
      I.Separator(ctx)
      I.TextWrapped(ctx,T('recover_job_id'))
      layout('recover_row',2,295,{
        function() full_width(); changed,recovery=I.InputText(ctx,'##recovery',recovery) end,
        function() if icon_button(T('recover_monitor_job'),'reset',-1) then launch('recover',{job=recovery,output=workflow==6 and coverOutputKeys[coverOutput] or workflow==7 and coverOutputKeys[humOutput] or outputKeys[output]}) end end,
      },{1.65,1})
    end
  end
end

local first=true
local windowWidth, windowHeight = 820, 920
-- The native close/collapse glyphs scale with the title font. Keep the
-- larger font active for Begin/End, and restore the normal font for controls.
local titlebarFont,titlebarBodyFont,titlebarFontTried
local function push_titlebar_font()
  if not titlebarFontTried then
    titlebarFontTried=true
    pcall(function()
      local size=I.GetFontSize(ctx)
      titlebarBodyFont=rawget(I,'GetFont') and I.GetFont(ctx) or nil
      if not titlebarBodyFont then
        titlebarBodyFont=I.CreateFont('sans-serif',size)
        I.Attach(ctx,titlebarBodyFont)
      end
      local font=I.CreateFont('sans-serif',math.floor(size*1.35+0.5))
      if font then I.Attach(ctx,font); titlebarFont=font end
    end)
  end
  if titlebarFont and titlebarBodyFont then
    return pcall(function() I.PushFont(ctx,titlebarFont) end)
  end
  return false
end
-- Collapse/expand fix. ReaImGui leak: while collapsed, REAPER resizes the
-- native window to the titlebar and that shrunken size (e.g. 619x33) gets
-- saved into the ImGui ini; expanding then restores the 33px height, so the
-- window looks unexpandable. IsWindowCollapsed was removed from ReaImGui, so
-- we track state via Begin's visible flag instead: while collapsed Begin
-- returns false. The last good size is remembered while expanded; when the
-- window becomes visible again (expanded, or loaded collapsed from the ini),
-- the remembered size is forced back with SetNextWindowSize(Cond_Always).
local collapsedSeen, restoreNext = false, false
local function loop()
  local success, err=xpcall(function()
    poll()
    if first or restoreNext then
      I.SetNextWindowSize(ctx,windowWidth,windowHeight,restoreNext and I.Cond_Always or I.Cond_FirstUseEver)
      restoreNext=false; first=false
    end
    -- Compact native controls, subtle borders and rounded corners.
    -- PushStyleVar is called once per frame outside Begin/End; each push is
    -- pcall-guarded and counted so PopStyleVar pops exactly what was pushed.
    local styleVarsPushed = 0
    for _, sv in ipairs({
      { 'StyleVar_WindowPadding',  12, 10 },
      { 'StyleVar_ItemSpacing',      8, 7 },
      { 'StyleVar_FramePadding',    10, 5 },
      { 'StyleVar_WindowRounding',  8 },
      { 'StyleVar_FrameRounding',   6 },
      { 'StyleVar_ChildRounding',   8 },
      { 'StyleVar_PopupRounding',   6 },
      { 'StyleVar_FrameBorderSize', 1 },
      { 'StyleVar_GrabRounding',    6 },
    }) do
      local ok = pcall(function()
        if sv[3] then I.PushStyleVar(ctx, I[sv[1]], sv[2], sv[3])
        else I.PushStyleVar(ctx, I[sv[1]], sv[2]) end
      end)
      if ok then styleVarsPushed = styleVarsPushed + 1 end
    end
    local colorsPushed=apply_theme()
    local largerTitle=push_titlebar_font()
    local visible, open=I.Begin(ctx,'YuE2 REAPER MLX',true)
    if visible then
      if largerTitle then I.PushFont(ctx,titlebarBodyFont) end
      local okDraw, errDraw=xpcall(controls,debug.traceback)
      if largerTitle then I.PopFont(ctx) end
      if collapsedSeen then
        collapsedSeen=false
        restoreNext=true -- just expanded: force the remembered size back
      else
        local w, h = I.GetWindowSize(ctx)
        if w and h and w > 0 and h > 0 then
          windowWidth, windowHeight = w, h
        end
      end
      I.End(ctx)
      if largerTitle then I.PopFont(ctx) end
      if styleVarsPushed > 0 then pcall(function() I.PopStyleVar(ctx, styleVarsPushed) end) end
      if colorsPushed > 0 then I.PopStyleColor(ctx,colorsPushed) end
      if not okDraw then error(errDraw) end
    else
      if largerTitle then I.PopFont(ctx) end
      if styleVarsPushed > 0 then pcall(function() I.PopStyleVar(ctx, styleVarsPushed) end) end
      if colorsPushed > 0 then I.PopStyleColor(ctx,colorsPushed) end
      if open then collapsedSeen=true end
      promptField:release()
    end
    if open then r.defer(loop) end
  end,debug.traceback)
  if not success then r.MB(err,T('err_title'),0) end
end
r.defer(loop)
