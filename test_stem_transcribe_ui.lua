-- Exercise split -> completed result -> optional manual transcription in a fake REAPER.
-- No external process, model, or actual audio processing is launched.
local checks=0
local function same(a,b,label)
  checks=checks+1
  assert(a==b,(label or '')..': '..tostring(a)..' ~= '..tostring(b))
end
local function shellq(s) return "'"..s:gsub("'","'\\''").."'" end
local function write(path,data)
  local f=assert(io.open(path,'wb')); f:write(data); f:close()
end
local function read(path)
  local f=assert(io.open(path,'rb')); local s=f:read('*a'); f:close(); return s
end
local execute,getenv=os.execute,os.getenv
local home=os.tmpname()
os.remove(home)
local root=home..'/Library/Application Support/YuE2 REAPER'
local fakeUI=home..'/imgui'

local function run()
  assert(execute('mkdir -p '..shellq(root..'/Studio/.venv/bin')..' '..shellq(fakeUI)))
  for _,name in ipairs({'localization.lua','presets.lua','prompt_wrap.lua','section_tags.lua'}) do
    write(root..'/'..name,read(name))
  end
  write(root..'/Studio/.venv/bin/python','')
  write(root..'/bridge.py','')
  write(fakeUI..'/imgui.lua','return function() return _G.__stem_test_imgui end')
  local source=home..'/input.wav'
  local bass=home..'/бас "1".wav'
  local vocals=home..'/lead 🎵.wav'
  local drums=home..'/drums.wav'
  for _,path in ipairs({source,bass,vocals,drums}) do write(path,'fixture') end

  os.getenv=function(name) if name=='HOME' then return home end; return getenv(name) end
  local commands={}
  os.execute=function(command) commands[#commands+1]=command; return true end
  local persisted={language='en',split_import='false',bp_onset='0.65',
    bp_minlen='150',bp_pitchbends='false'}
  local pending,clock,guid= nil,0,0
  local chosenFile=source
  local importedPaths={}
  local currentProject=1
  local cursors={[1]=2,[2]=80}
  local positions={}
  local midiItems,midiNotes,midiControls={},{},{}
  local selection={
    {path=bass,name='Bass item',offset=1.25,length=2.5,pos=8},
    {path=vocals,name='Vocals item',offset=0.5,length=1.75,pos=10},
  }
  reaper=setmetatable({
    ImGui_GetBuiltinPath=function() return fakeUI end,
    GetExtState=function(_,key) return persisted[key] or '' end,
    SetExtState=function(_,key,value) persisted[key]=value end,
    MB=function(message) error(message) end,
    time_precise=function() return clock end,
    genGuid=function() guid=guid+1; return tostring(guid) end,
    RecursiveCreateDirectory=function(path) assert(execute('mkdir -p '..shellq(path))) end,
    EnumProjects=function() return currentProject end,
    GetCursorPositionEx=function(project) return cursors[project] end,
    GetUserFileNameForRead=function() return true,chosenFile end,
    PCM_Source_CreateFromFile=function(path) importedPaths[path]=true; return path end,
    GetMediaSourceLength=function() return 10,false end,
    CountSelectedMediaItems=function() return #selection end,
    GetSelectedMediaItem=function(_,index) return selection[index+1] end,
    GetActiveTake=function(item) return item end,
    TimeMap2_timeToQN=function(_,pos) return pos*2 end,
    CreateNewMIDIItemInProj=function(_,start,ending,isQN)
      local item={start=start,ending=ending,isQN=isQN}
      midiItems[#midiItems+1]=item; return item
    end,
    MIDI_GetPPQPosFromProjTime=function(item,at) return (at-item.start)*960 end,
    MIDI_GetPPQPosFromProjQN=function(item,qn) return (qn-item.start)*480 end,
    MIDI_InsertNote=function(_,_,_,st,en,ch,pitch,vel)
      midiNotes[#midiNotes+1]={st,en,ch,pitch,vel}; return true
    end,
    MIDI_InsertCC=function(_,_,_,at,status,ch,d1,d2)
      midiControls[#midiControls+1]={at,status,ch,d1,d2}; return true
    end,
    TakeIsMIDI=function(take) return take.midi or false end,
    GetMediaItemTake_Source=function(take) return take.path end,
    GetMediaSourceFileName=function(path) return path end,
    GetMediaItemTakeInfo_Value=function(take,key)
      if key=='D_STARTOFFS' then return take.offset end
      if key=='D_PLAYRATE' then return take.rate or 1 end
      return 0
    end,
    GetMediaItemInfo_Value=function(item,key)
      return key=='D_LENGTH' and item.length or item.pos
    end,
    GetTakeNumStretchMarkers=function() return 0 end,
    GetTakeName=function(take) return take.name end,
    CountTracks=function() return 0 end,
    GetTrack=function() return {} end,
    AddMediaItemToTrack=function() return {} end,
    AddTakeToMediaItem=function() return {} end,
    SetMediaItemTake_Source=function() return true end,
    SetMediaItemInfo_Value=function(_,key,value)
      if key=='D_POSITION' then
        positions[#positions+1]={project=currentProject,pos=value}
      end
      return true
    end,
    defer=function(fn) pending=fn end,
  },{__index=function() return function() end end})
  local workflowChoice='Split mix to stems'
  local engineChoice,sourceChoice,activeCombo
  local buttons={}
  local texts={}
  local checkboxChoice
  local comboChoices,comboOptions={},{}
  local engineOptions={}
  local workflowOptions={}
  local workflowOrder={}
  local closeWindow=false
  local comboValues={}
  local sliderChoices,sliderRanges={},{}
  local tableDepth=0
  local disabledDepth=0
  local primaryButtons={}
  local click,used
  local I={
    CreateContext=function() return {} end,
    Begin=function() return true,not closeWindow end,
    GetWindowSize=function() return 820,920 end,
    GetContentRegionAvail=function() return 796 end,
    BeginTable=function() tableDepth=tableDepth+1; return true end,
    TableNextColumn=function() assert(tableDepth>0) end,
    EndTable=function() assert(tableDepth>0); tableDepth=tableDepth-1 end,
    BeginDisabled=function() disabledDepth=disabledDepth+1 end,
    EndDisabled=function() assert(disabledDepth>0); disabledDepth=disabledDepth-1 end,
    GetFontSize=function() return 14 end,
    CreateFont=function() return {} end,
    BeginCombo=function(_,label)
      activeCombo=label
      return (label=='##Workflow' and workflowChoice~=nil)
        or (label=='##Transcription engine' and engineChoice~=nil)
        or (label=='##Source' and sourceChoice~=nil)
    end,
    Selectable=function(_,label)
      if activeCombo=='##Workflow' then
        workflowOptions[label]=true
        workflowOrder[#workflowOrder+1]=label
        if label==workflowChoice then workflowChoice=nil; return true end
      end
      if activeCombo=='##Transcription engine' then
        engineOptions[label]=true
        if label==engineChoice then engineChoice=nil; return true end
      end
      if activeCombo=='##Source' and label==sourceChoice then sourceChoice=nil; return true end
      return false
    end,
    Combo=function(_,label,value,items)
      comboOptions[label]=items
      comboValues[label]=value
      local choice=comboChoices[label]
      if choice~=nil then comboChoices[label]=nil; return true,choice end
      return false,value
    end,
    Checkbox=function(_,label,value)
      if checkboxChoice and checkboxChoice.label==label then
        local choice=checkboxChoice.value
        checkboxChoice=nil
        return true,choice
      end
      return false,value
    end,
    TextWrapped=function(_,value) texts[#texts+1]=value end,
    SliderInt=function(_,label,value,minimum,maximum)
      label=label:gsub('^##','')
      sliderRanges[label]={minimum,maximum}
      local choice=sliderChoices[label]
      if choice~=nil then sliderChoices[label]=nil; return true,choice end
      return false,value
    end,
    InputText=function(_,_,value) return false,value end,
    Button=function(_,label,width,height)
      buttons[label]=true
      if height==36 then primaryButtons[#primaryButtons+1]={label=label,width=width,disabled=disabledDepth>0} end
      if label==click and disabledDepth==0 then click=nil; used=true; return true end
      return false
    end,
  }
  _G.__stem_test_imgui=setmetatable(I,{__index=function() return function() end end})
  local function frame(button)
    click,used=button,false
    buttons={}
    texts={}
    primaryButtons={}
    clock=clock+1
    local fn=assert(pending); pending=nil; fn()
    assert(pending,'UI stopped')
    assert(tableDepth==0,'table stack leaked')
    assert(disabledDepth==0,'disabled stack leaked')
    same(#primaryButtons,1,'one primary action for workflow')
    same(primaryButtons[1].width,-1,'full-width primary action')
    if button then same(used,true,'button clicked: '..button) end
  end
  dofile('YuE2 REAPER.lua')
  frame('Choose audio file')
  same(workflowOptions['Selected Item(s) to MIDI'],nil,'removed workflow absent')
  for _,name in ipairs({'Create','Audio to MIDI','Multitrack MIDI (files)','Split mix to MIDI','Split mix to stems','Cover','Hum'}) do
    same(workflowOptions[name],true,'workflow retained: '..name)
  end
  local workflowCount=0
  for _ in pairs(workflowOptions) do workflowCount=workflowCount+1 end
  same(workflowCount,7,'exactly seven workflows')
  same(table.concat(workflowOrder,'|'),'Create|Cover|Hum|Audio to MIDI|Multitrack MIDI (files)|Split mix to MIDI|Split mix to stems','workflow display order')
  frame('Split mix to stems')
  same(#commands,1,'separation started')
  local request=root..'/requests/1'
  same(read(request..'/source.txt'),source,'split source')
  local state='state=done\nexport_dir='..home..'\nstems_json={"bass":"'..home..'/\\u0431\\u0430\\u0441 \\"1\\".wav","vocals":"'..home..'/lead \\ud83c\\udfb5.wav","drums":"'..drums..'"}\n'
  write(request..'/state.txt',state)
  frame()
  same(buttons['Transcribe stems to MIDI'],nil,'no direct transcription button')
  same(buttons['Import stems here'],true,'manual stem import remains')
  same(buttons['Show export'],true,'show export remains')
  same(#commands,1,'completed split does not launch transcription')
  same(#positions,0,'split import off overrides global MIDI auto-import')
  same(buttons['Import here now'],nil,'no unrelated audio/MIDI import button for stems')
  frame('Import stems here')
  same(importedPaths[bass],true,'Unicode and escaped quotes in path')
  same(importedPaths[vocals],true,'Unicode surrogate pair in path')
  same(importedPaths[drums],true,'drums still imported as audio')
  same(#positions,3,'all stems imported manually')
  for _,p in ipairs(positions) do
    same(p.project,1,'manual import current project')
    same(p.pos,2,'manual import current cursor')
  end
  same(#commands,1,'import does not launch transcription')

  -- The user explicitly changes workflow, chooses a model and an audio file.
  workflowChoice='Audio to MIDI'
  engineChoice='Basic Pitch (Spotify, CPU)'
  chosenFile=bass
  frame('Choose audio file')
  same(engineOptions['SheetSage2 (MLX Studio)'],true,'SheetSage2 remains available')
  same(engineOptions['Basic Pitch (Spotify, CPU)'],true,'Basic Pitch remains available')
  same(#commands,1,'changing workflow and choosing a file does not start work')
  frame('Transcribe to MIDI')
  same(#commands,2,'manual transcription started')
  same(commands[2]:find("'transcribe'",1,true)~=nil,true,'worker action')
  local second=root..'/requests/2'
  same(read(second..'/transcribe_mode.txt'),'files','no repeated separation')
  same(read(second..'/engine.txt'),'basic_pitch','engine')
  same(read(second..'/bp_include_pitch_bends.txt'),'false','pitch bend setting reaches Python')
  same(read(second..'/bp_min_note_length_ms.txt'),'150','minimum length setting reaches Python')
  same(read(second..'/bp_onset_threshold.txt'),'0.65','onset threshold reaches Python')
  same(read(second..'/task.txt'),'full','task')
  same(read(second..'/sources.txt'),
    'бас "1".wav\t'..bass..'\t0.000000000\t0.000000000\t0.000000000','only manually selected file')
  same(read(request..'/state.txt'),state,'previous job preserved')
  same(io.open(request..'/sources.txt','rb'),nil,'no mutation of completed split request')
  frame()
  same(primaryButtons[1].label,'Cancel job','transcription start replaced by cancel')
  same(primaryButtons[1].disabled,false,'transcription cancel enabled')

  local function finish(id)
    write(root..'/requests/'..id..'/state.txt','state=cancelled\n')
    frame()
  end
  local itemManifest='Bass item\t'..bass..'\t1.250000000\t2.500000000\t6.000000000'
  local secondsManifest=home..'/seconds.notes.tsv'
  write(secondsManifest,'SECONDS\nTRACK\tVoice\t2.000000000\t1.500000000\nN\t0\t0.5\t3\t60\t80\nC\t0.25\t224\t3\t127\t127\nC\t0.5\t176\t3\t1\t100\n')
  write(second..'/state.txt','state=done\nnotes='..secondsManifest..'\ntracks=1\n')
  frame()
  same(#midiItems,1,'seconds MIDI item imported')
  same(midiItems[1].start,3.5,'seconds item anchor')
  same(midiItems[1].isQN,false,'seconds mode')
  same(table.concat(midiNotes[1],','),'0.0,480.0,3,60,80','seconds note preserved')
  same(table.concat(midiControls[1],','),'240.0,224,3,127,127','seconds bend bytes and time')
  same(table.concat(midiControls[2],','),'480.0,176,3,1,100','seconds CC bytes and time')
  workflowChoice='Multitrack MIDI (files)'
  chosenFile=bass
  frame('Add audio file')
  chosenFile=vocals
  frame('Add audio file')
  frame('Transcribe to MIDI')
  local third=root..'/requests/3'
  same(read(third..'/transcribe_mode.txt'),'files','multitrack file mode')
  same(read(third..'/sources.txt'),
    'бас "1".wav\t'..bass..'\t0.000000000\t0.000000000\t0.000000000\n'..
    'lead 🎵.wav\t'..vocals..'\t0.000000000\t0.000000000\t0.000000000','multiple files selected')
  local ppqManifest=home..'/ppq.notes.tsv'
  write(ppqManifest,'PPQ\t480\nTRACK\tVoice\t480\nN\t0\t480\t3\t60\t80\nC\t240\t224\t3\t0\t64\n')
  write(third..'/state.txt','state=done\nnotes='..ppqManifest..'\ntracks=1\n')
  frame()
  same(#midiItems,2,'PPQ MIDI item imported')
  same(midiItems[2].isQN,true,'PPQ mode')
  same(midiItems[2].start,4,'PPQ anchor')
  same(table.concat(midiControls[3],','),'240.0,224,3,0,64','PPQ bend bytes and time')
  workflowChoice='Split mix to MIDI'
  chosenFile=source
  frame('Choose audio file')
  frame('Transcribe to MIDI')
  local fourth=root..'/requests/4'
  same(read(fourth..'/transcribe_mode.txt'),'split','split file still separates mix')
  same(read(fourth..'/sources.txt'),'input.wav\t'..source..'\t0.000000000\t0.000000000\t0.000000000','split file source')

  finish(4)
  sourceChoice='Selected REAPER item'
  frame('Transcribe to MIDI')
  same(#commands,4,'split rejects multiple selected audio items')
  selection[2]=nil
  selection[1].midi=true
  frame('Transcribe to MIDI')
  same(#commands,4,'split rejects MIDI items')
  selection[1].midi=false
  frame('Transcribe to MIDI')
  local fifth=root..'/requests/5'
  same(read(fifth..'/transcribe_mode.txt'),'split','split item still separates mix')
  same(read(fifth..'/sources.txt'),itemManifest,'split item preserves crop and timeline anchor')
  same(persisted.mix_midi_source_mode,'1','mix source choice saved')
  finish(5)
  workflowChoice='Audio to MIDI'
  frame()
  same(buttons['Choose audio file'],true,'single file workflow still available')
  workflowChoice='Split mix to MIDI'
  frame()
  same(buttons['Choose audio file'],nil,'mix item choice restored')

  -- Separator auto-import is independent of the MIDI auto-import setting.
  workflowChoice='Audio to MIDI'
  checkboxChoice={label='Auto-import MIDI to original project',value=false}
  frame()
  workflowChoice='Split mix to stems'
  checkboxChoice={label='Import stems into REAPER',value=true}
  chosenFile=source
  cursors[1]=12
  frame('Choose audio file')
  frame('Split mix to stems')
  same(#commands,6,'split job with auto-import started')
  cursors[1]=50
  write(root..'/requests/6/state.txt',state)
  frame()
  same(#positions,6,'auto-import uses the separator checkbox, not MIDI setting')
  for i=4,6 do
    same(positions[i].project,1,'auto-import original project')
    same(positions[i].pos,12,'auto-import captured cursor')
  end
  frame()
  same(#positions,6,'completed result imported only once')

  cursors[1]=25
  frame('Split mix to stems')
  same(#commands,7,'next split job started')
  currentProject=2
  cursors[2]=80
  write(root..'/requests/7/state.txt',state)
  frame()
  same(#positions,6,'no auto-import into a different project')
  same(buttons['Import stems here'],true,'manual import after project switch remains')
  local warned=false
  for _,value in ipairs(texts) do
    if value:find('project changed',1,true) then warned=true end
  end
  same(warned,true,'project change notice displayed')
  frame('Import stems here')
  same(#positions,9,'manual import after project switch')
  for i=7,9 do
    same(positions[i].project,2,'explicit manual import current project')
    same(positions[i].pos,80,'explicit manual import current cursor')
  end

  frame('Split mix to stems')
  same(#commands,8,'another split started')
  finish(8)
  same(buttons['Import stems here'],nil,'cancelled next job does not expose stale stem results')
  same(comboOptions['##split_stems'],'2\0'..'4\0','four-stem model options')
  comboChoices['##split_stems']=0
  comboChoices['##split_two_stems']=2
  frame('Split mix to stems')
  same(read(root..'/requests/9/n_stems.txt'),'2','two stem count')
  same(read(root..'/requests/9/two_stems.txt'),'bass','bass target selected')
  finish(9)
  comboChoices['##split_model']=2
  comboChoices['##split_two_stems']=5
  frame('Split mix to stems')
  same(comboOptions['##split_stems'],'2\0'..'6\0','six-stem model options')
  same(read(root..'/requests/10/two_stems.txt'),'guitar','guitar target selected')
  finish(10)
  comboChoices['##split_stems']=1
  frame('Split mix to stems')
  same(read(root..'/requests/11/n_stems.txt'),'6','all six stems')
  finish(11)
  comboChoices['##split_model']=0
  frame('Split mix to stems')
  same(read(root..'/requests/12/n_stems.txt'),'4','switch back to native four stems')
  finish(12)
  -- Change the actual separator settings, close the script, and reopen it.
  comboChoices['##split_model']=2
  comboChoices['##split_stems']=0
  comboChoices['##split_two_stems']=5
  checkboxChoice={label='Import stems into REAPER',value=false}
  frame()
  same(persisted.workflow,'5','last workflow saved')
  closeWindow=true
  local fn=assert(pending); pending=nil; fn()
  same(pending,nil,'window closed')
  closeWindow=false
  dofile('YuE2 REAPER.lua')
  frame()
  same(buttons['Split mix to stems'],true,'last workflow restored automatically')
  same(buttons['Generate'],nil,'did not reset to Create')
  same(comboValues['##split_model'],2,'six-stem model restored')
  same(comboValues['##split_stems'],0,'two stems restored')
  same(comboValues['##split_two_stems'],5,'guitar target restored')
  same(persisted.split_import,'false','import preference retained')
  frame('Choose audio file')
  frame('Split mix to stems')
  same(read(root..'/requests/13/model.txt'),'htdemucs_6s','reopened UI uses saved model')
  same(read(root..'/requests/13/n_stems.txt'),'2','reopened UI uses saved count')
  same(read(root..'/requests/13/two_stems.txt'),'guitar','reopened UI uses saved target')
  finish(13)
  currentProject=1; cursors[1]=2
  comboChoices['##split_source']=0
  selection[1].midi=true
  frame('Split mix to stems')
  same(#commands,13,'separator rejects MIDI item')
  selection[1].midi=false; selection[1].rate=1.25
  frame('Split mix to stems')
  same(#commands,13,'separator rejects stretched item')
  selection[1].rate=1
  selection[2]={path=vocals,name='Other item',offset=0,length=1,pos=10}
  frame('Split mix to stems')
  same(#commands,13,'separator rejects multiple items')
  selection[2]=nil
  checkboxChoice={label='Import stems into REAPER',value=true}
  frame('Split mix to stems')
  local fourteenth=root..'/requests/14'
  same(read(fourteenth..'/sources.txt'),itemManifest,'separator receives exact selected item region')
  same(io.open(fourteenth..'/source.txt','rb'),nil,'no fallback to whole file')
  cursors[1]=100
  write(fourteenth..'/state.txt',state)
  frame()
  same(#positions,12,'cropped split imported once')
  for i=10,12 do same(positions[i].pos,2,'cropped split retains original cursor placement') end
  comboChoices['##split_model']=3
  sliderChoices['Segment (seconds)']=30
  frame('Split mix to stems')
  same(sliderRanges['Segment (seconds)'][2],30,'MDX segment maximum')
  same(read(root..'/requests/15/segment.txt'),'30','MDX sends chosen segment')
  finish(15)
  for offset,model in ipairs({0,1,2}) do
    comboChoices['##split_model']=model
    frame('Split mix to stems')
    same(sliderRanges['Segment (seconds)'][2],7,'HTDemucs segment maximum')
    same(read(root..'/requests/'..(15+offset)..'/segment.txt'),'7','HTDemucs sends safe clamped segment')
    finish(15+offset)
  end

  -- Closing the window mid-job must not orphan the background request.
  frame('Split mix to stems')
  same(persisted.pending_request,'19','unfinished request saved')
  local nineteenth=root..'/requests/19'
  write(nineteenth..'/state.txt','state=running\nmessage=Separating\nfraction=0.4\n')
  closeWindow=true
  local closing=assert(pending); pending=nil; closing()
  same(pending,nil,'window closed during split')
  closeWindow=false
  currentProject=2
  dofile('YuE2 REAPER.lua')
  frame()
  same(#commands,19,'reopened window did not start another worker')
  same(buttons['Cancel job'],true,'reattached to running request')
  same(buttons['Open request logs'],true,'original request logs available')
  write(nineteenth..'/state.txt',state)
  frame()
  same(persisted.pending_request,'','finished request cleared')
  same(#positions,12,'no automatic import after reopening')
  same(buttons['Import stems here'],true,'restored result can be imported manually')
  frame('Import stems here')
  same(#positions,15,'restored result manually imported')
  for i=13,15 do same(positions[i].project,2,'manual import into chosen project') end

  -- A request may finish while the UI is closed; its result is still visible.
  currentProject=1
  frame('Split mix to stems')
  same(persisted.pending_request,'20','next unfinished request saved')
  closeWindow=true
  closing=assert(pending); pending=nil; closing()
  write(root..'/requests/20/state.txt',state)
  closeWindow=false
  dofile('YuE2 REAPER.lua')
  frame()
  same(#commands,20,'completed request not relaunched')
  same(#positions,15,'completed while closed is not auto-imported')
  same(buttons['Import stems here'],true,'completed while closed result available')
  same(persisted.pending_request,'','completed recovered request cleared')

  frame('Split mix to stems')
  local twentyFirst=root..'/requests/21'
  write(twentyFirst..'/state.txt','state=running\n')
  closeWindow=true
  closing=assert(pending); pending=nil; closing()
  closeWindow=false
  dofile('YuE2 REAPER.lua')
  frame('Cancel job')
  same(read(twentyFirst..'/cancel'),'1','cancel targets restored request')
  same(#commands,21,'cancel does not launch another worker')
  local function hasText(value)
    for _,text in ipairs(texts) do if text:find(value,1,true) then return true end end
    return false
  end
  write(twentyFirst..'/state.txt','state=running\nmessage=Still working\n')
  frame()
  same(buttons['Cancel job'],nil,'no duplicate cancellation button')
  same(primaryButtons[1].label,'Cancelling...','waiting uses shared primary action')
  same(primaryButtons[1].disabled,true,'waiting cannot be clicked')
  same(hasText('Cancellation requested. Waiting for the background process to finish.'),true,'cancellation remains visible after polling')
  closeWindow=true
  closing=assert(pending); pending=nil; closing()
  closeWindow=false
  dofile('YuE2 REAPER.lua')
  frame()
  same(buttons['Cancel job'],nil,'cancellation restored after reopening')
  same(hasText('Cancellation requested. Waiting for the background process to finish.'),true,'cancellation hint restored')
  finish(21)
  same(persisted.pending_request,'','cancelled restored request cleared')
  same(buttons['Import stems here'],nil,'cancelled restored result not exposed')

  -- Race: a worker can complete just after the user asks to cancel.
  frame('Split mix to stems')
  local twentySecond=root..'/requests/22'
  write(twentySecond..'/state.txt','state=running\n')
  frame('Cancel job')
  write(twentySecond..'/state.txt',state)
  frame()
  same(#positions,15,'cancelled request never auto-imports a late completion')
  same(buttons['Import stems here'],true,'late completion remains manually importable')
  same(hasText('The request finished before cancellation took effect.'),true,'late completion explained')
  same(persisted.pending_request,'','late completion cleared')
  frame('Split mix to stems')
  same(#commands,23,'next request starts normally')
  frame()
  same(buttons['Cancel job'],true,'new request can be cancelled')
  same(buttons['Split mix to stems'],nil,'split start replaced by cancel')
  finish(23)
end
local ok,err=xpcall(run,debug.traceback)
os.execute,os.getenv=execute,getenv
execute('rm -rf '..shellq(home))
assert(ok,err)
print('Stem transcription UI: '..checks..' checks PASS')
