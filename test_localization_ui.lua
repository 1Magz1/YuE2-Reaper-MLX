-- Mocked-reaper UI test for the main script: language switch, persistence,
-- rendered strings and request payload keys. No REAPER process is required.
local checks=0
local function same(a,b,msg)
  checks=checks+1
  if a~=b then error((msg or '')..': '..tostring(a)..' ~= '..tostring(b),2) end
end
local function truthy(value,msg)
  checks=checks+1
  if not value then error(msg or 'assertion failed',2) end
end
local function shellq(s)
  return "'"..tostring(s):gsub("'","'\\''").."'"
end
local function readFile(path)
  local f=assert(io.open(path,'rb'))
  local s=f:read('*a'); f:close(); return s
end
local function writeFile(path,content)
  local f=assert(io.open(path,'wb'))
  f:write(content); f:close()
end
local function copyFile(src,dst)
  writeFile(dst,readFile(src))
end

local fakeHome
local realExecute=os.execute
local realGetenv=os.getenv
local function runTests()
  local shellTmp=os.tmpname()
  realExecute('rm -f '..shellq(shellTmp))
  fakeHome=shellTmp
  realExecute('mkdir -p '..shellq(fakeHome))
  local root=fakeHome..'/Library/Application Support/YuE2 REAPER'
  local studio=root..'/Studio'
  local imguiDir=fakeHome..'/imgui'
  realExecute('mkdir -p '..shellq(studio..'/.venv/bin')..' '..shellq(imguiDir))
  writeFile(studio..'/.venv/bin/python','')
  writeFile(root..'/bridge.py','')
  for _,name in ipairs({'localization.lua','presets.lua','prompt_wrap.lua','section_tags.lua'}) do
    copyFile(name,root..'/'..name)
  end
  writeFile(imguiDir..'/imgui.lua',[[
return function(version)
  assert(version == '0.9.3', 'unexpected ImGui API version')
  return _G.__mock_imgui
end
]])

  os.getenv=function(name)
    if name=='HOME' then return fakeHome end
    return realGetenv(name)
  end
  local capturedCommands={}
  os.execute=function(cmd)
    if type(cmd)=='string' and cmd:match('^mkdir %-p ') then return realExecute(cmd) end
    capturedCommands[#capturedCommands+1]=cmd
    return true
  end

  local extState={language='',lastJob=''}
  local writes={}
  local function setExt(section,key,value,persist)
    same(section,'YuE2 REAPER MLX','extstate section')
    extState[key]=value
    writes[key]=(writes[key] or 0)+1
    extState.setKey=key
    extState.persist=persist
    if key=='language' then extState.setCount=(extState.setCount or 0)+1 end
  end
  local function getExt(section,key)
    same(section,'YuE2 REAPER MLX','getextstate section')
    if key=='language' then return extState.language end
    if key=='last_job' then return extState.lastJob end
    return extState[key] or ''
  end

  local deferred=nil
  local mbCalls={}
  local clock=100
  local r={
    ImGui_GetBuiltinPath=function() return imguiDir end,
    GetExtState=getExt,
    SetExtState=setExt,
    MB=function(msg,title,kind)
      mbCalls[#mbCalls+1]={msg=msg,title=title,kind=kind}
      return 0
    end,
    time_precise=function() return clock end,
    genGuid=function() return '0123456789abcdef0123456789abcdef' end,
    RecursiveCreateDirectory=function(path)
      realExecute('mkdir -p '..shellq(path))
      return 0
    end,
    EnumProjects=function() return 1 end,
    GetCursorPositionEx=function() return 0 end,
    defer=function(fn) deferred=fn end,
  }
  _G.reaper=r

  local ui={select={},labels={},buttons={},combos={},sliders={},inputs={},checks={}}
  local I={
    Cond_FirstUseEver=1,
    CreateContext=function(name) same(name,'YuE2 REAPER MLX','context name'); return {} end,
    SetNextWindowSize=function() end,
    Begin=function(ctx,title,open) ui.windowTitle=title; return true,true end,
    GetWindowSize=function() return 820,920 end,
    Dummy=function() end,
    End=function() end,
    Text=function(ctx,text) ui.labels[#ui.labels+1]=tostring(text) end,
    TextWrapped=function(ctx,text) ui.labels[#ui.labels+1]=tostring(text) end,
    Separator=function() end,
    SameLine=function() end,
    BeginDisabled=function() end,
    EndDisabled=function() end,
    Button=function(ctx,label,w,h)
      ui.buttons[#ui.buttons+1]=label
      if ui.clickButton==label then ui.clickButton=nil; ui.clickConsumed=true; return true end
      return false
    end,
    BeginCombo=function(ctx,label,preview)
      -- The real UI puts the visible label above a hidden ImGui ID.
      label=label:gsub('^##','')
      ui.combos[#ui.combos+1]={label=label,preview=preview}
      local choice=ui.select[label]
      ui.activeCombo=choice and {label=label,choice=choice} or nil
      return choice~=nil
    end,
    Selectable=function(ctx,label,selected)
      local active=ui.activeCombo
      if active and label==active.choice then
        ui.chosen={label=active.label,choice=label}
        return true
      end
      return false
    end,
    EndCombo=function() ui.activeCombo=nil end,
    SliderInt=function(ctx,label,value,min,max)
      ui.sliders[#ui.sliders+1]={label=label,value=value}
      return false,value
    end,
    InputText=function(ctx,label,value)
      ui.inputs[#ui.inputs+1]={label=label,value=value}
      return false,value
    end,
    InputTextMultiline=function(ctx,label,text)
      ui.inputs[#ui.inputs+1]={label=label,value=text}
      return false,text
    end,
    Checkbox=function(ctx,label,value)
      ui.checks[#ui.checks+1]={label=label,value=value}
      if ui.changeCheckbox and ui.changeCheckbox.label==label then
        local nextValue=ui.changeCheckbox.value; ui.changeCheckbox=nil
        return true,nextValue
      end
      return false,value
    end,
    ProgressBar=function() end,
    GetContentRegionAvail=function() return 500 end,
    GetTextLineHeight=function() return 16 end,
    CalcTextSize=function(ctx,text) return #tostring(text)*8 end,
    IsItemActive=function() return false end,
    CreateFunctionFromEEL=function() return nil end,
    StyleVar_FrameRounding=7,
    PushStyleVar=function(ctx,var,value) ui.styleVars=ui.styleVars or {}; ui.styleVars[#ui.styleVars+1]={var=var,value=value} end,
    PopStyleVar=function(ctx,count) ui.styleVarsPopped=true end,
  }
  _G.__mock_imgui=I

  local function hasLabel(value)
    for _,text in ipairs(ui.labels) do
      if text==value or text:find(value,1,true) then return true end
    end
    return false
  end
  local function hasButton(value)
    for _,label in ipairs(ui.buttons) do if label==value then return true end end
    return false
  end
  local function combo(label)
    for _,item in ipairs(ui.combos) do
      if item.label==label then return item end
    end
    return nil
  end
  local function frame()
    ui.labels={}; ui.buttons={}; ui.combos={}; ui.sliders={}; ui.inputs={}; ui.checks={}
    ui.chosen=nil; ui.clickConsumed=false; mbCalls={}
    truthy(deferred~=nil,'main script did not defer loop')
    local fn=deferred; deferred=nil
    fn()
    ui.select={}; ui.clickButton=nil
    truthy(#mbCalls==0,'frame error: '..tostring(mbCalls[1] and (mbCalls[1].msg..' / '..tostring(mbCalls[1].title))))
    truthy(deferred~=nil,'loop was not rescheduled')
  end

  -- First run: default English, no saved language.
  dofile('YuE2 REAPER.lua')
  same(#mbCalls,0,'startup should not show errors')
  truthy(deferred~=nil,'loop deferred at startup')
  frame()
  same(ui.windowTitle,'YuE2 REAPER MLX','window title')
  truthy(hasLabel('Apple Silicon | M1 16 GB profile | localhost:8765'),'English subtitle')
  truthy(hasLabel('Status: idle'),'English idle status')
  truthy(hasLabel('Check / start Studio to begin.'),'English initial message')
  truthy(hasButton('Check / start Studio'),'English check button')
  truthy(hasButton('Open Studio in browser'),'English Studio button')
  truthy(hasButton('Open generated tracks folder'),'English tracks folder button')
  truthy(hasButton('Generate'),'English generate button')
  truthy(hasButton('Recover / monitor job'),'English recover button')
  same(combo('Language').preview,'English','English language preview')
  same(combo('Workflow').preview,'Create','English workflow preview')
  same(combo('Output mode').preview,'MIDI only (early stop)','English output preview')
  same(combo('Generation').preview,'Fast','English generation preview')
  same(combo('ABC planning').preview,'Full','English ABC preview')
  same(combo('Low Memory (Studio global)').preview,'On','English low memory preview')
  same(extState.setCount,nil,'no language write before selection')
  same(next(writes),nil,'opening UI does not rewrite defaults')
  frame()
  same(next(writes),nil,'idle redraw does not write settings')

  -- Switch to Russian: UI changes immediately and persists.
  ui.select={['Language']='Русский'}
  frame()
  same(ui.chosen and ui.chosen.label,'Language','language combo selected')
  same(ui.chosen and ui.chosen.choice,'Русский','Russian option selected')
  same(extState.language,'ru','Russian persisted')
  same(extState.persist,true,'persistent ExtState')
  same(extState.setCount,1,'one language write on switch')
  frame()  -- following frame renders every control in Russian
  truthy(hasLabel('Статус: ожидание'),'Russian idle status')
  truthy(hasLabel('Нажмите «Проверить / запустить Studio», чтобы начать.'),'Russian initial message')
  truthy(hasButton('Проверить / запустить Studio'),'Russian check button')
  truthy(hasButton('Сгенерировать'),'Russian generate button')
  same(combo('Язык').preview,'Русский','Russian language preview')
  same(combo('Сценарий').preview,'Создание','Russian workflow preview')
  same(combo('Режим вывода').preview,'Только MIDI (ранняя остановка)','Russian output preview')
  same(combo('Генерация').preview,'Быстро','Russian generation preview')
  same(combo('Планирование ABC').preview,'Полная','Russian ABC preview')
  same(combo('Low Memory (глобально в Studio)').preview,'Вкл.','Russian low memory preview')
  truthy(hasLabel('BPM и длительность — подсказки для промпта, а не точные ограничения.'),'Russian BPM hint')
  truthy(hasButton('Сбросить пресет'),'Russian reset preset button')
  same(extState.setCount,1,'language write count unchanged on redraw')

  -- Transcription workflow in Russian, including its local validation error.
  ui.select={['Сценарий']='Аудио в MIDI'}
  frame()
  same(ui.chosen and ui.chosen.choice,'Аудио в MIDI','transcribe workflow selected')
  frame()
  truthy(combo('Сценарий') and combo('Сценарий').preview=='Аудио в MIDI','Russian transcribe workflow preview')
  truthy(combo('Задача транскрибации') and combo('Задача транскрибации').preview=='Полная партитура','Russian transcription task preview')
  truthy(combo('Бюджет RAM (GiB)')==nil,'RAM budget is a slider')
  truthy(hasButton('Выбрать аудиофайл'),'Russian choose audio button')
  truthy(hasButton('Очистить список'),'Russian clear files button')
  truthy(hasButton('Транскрибировать в MIDI'),'Russian transcribe button')
  truthy(hasLabel('Только офлайн-транскрибация MLX. Простаивающая Studio, запущенная этим скриптом, будет остановлена для освобождения RAM. Новая песня не генерируется.'),'Russian offline hint')
  truthy(hasButton('Восстановить / отслеживать задание')==false,'recover hidden for transcribe workflow')
  -- Change a persisted setting, redraw, and verify that only the change writes.
  -- Use the actual translated labels from the localization module.
  local loc=dofile('localization.lua')
  local engineName=loc.t('ru','transcription_engine')
  ui.select={[engineName]=loc.t('ru','engine_basic_pitch')}
  frame()
  same(extState.engine,'2','transcription engine persisted')
  same(writes.engine,1,'changed engine written once')
  ui.changeCheckbox={label=loc.t('ru','bp_pitch_bends'),value=false}
  frame()
  same(extState.bp_pitchbends,'false','pitch bends persisted')
  same(writes.bp_pitchbends,1,'changed pitch bend written once')
  frame()
  same(writes.engine,1,'unchanged engine not rewritten')
  same(writes.bp_pitchbends,1,'unchanged pitch bend not rewritten')
  ui.clickButton='Транскрибировать в MIDI'
  frame()
  truthy(ui.clickConsumed,'transcribe button clicked')
  truthy(hasLabel('Сначала выберите аудио'),'Russian local validation message')
  same(#capturedCommands,0,'invalid transcribe must not launch worker')

  -- Back to Create and Generate: API payload values stay English keys.
  ui.select={['Сценарий']='Создание'}
  frame()
  same(ui.chosen and ui.chosen.choice,'Создание','create workflow selected')
  frame()
  truthy(hasLabel('Стилевой промпт'),'Russian style label')
  truthy(hasLabel('Текст песни / секции'),'Russian lyrics label')
  ui.clickButton='Сгенерировать'
  frame()
  truthy(ui.clickConsumed,'generate button clicked')
  same(#capturedCommands,1,'generate launched one worker')
  local request=fakeHome..'/Library/Application Support/YuE2 REAPER/requests/0123456789abcdef0123456789abcdef'
  same(readFile(request..'/lang.txt'),'ru','lang.txt written')
  same(readFile(request..'/output.txt'),'midi','output key stays English')
  same(readFile(request..'/preset.txt'),'fast','preset key stays English')
  same(readFile(request..'/cot.txt'),'full','cot key stays English')
  same(readFile(request..'/low.txt'),'on','low key stays English')
  same(readFile(request..'/budget.txt'),'8','budget value')
  same(readFile(request..'/seed.txt'),'','seed value')
  same(readFile(request..'/title.txt'),'','title value')
  same(readFile(request..'/lyrics.txt'),'[Intro]\n[Interlude]\n[Solo]\n[Outro]','lyrics value')
  truthy(readFile(request..'/style.txt'):find('approximately 60 seconds',1,true),'style prompt includes duration hint')
  truthy(capturedCommands[1]:find('bridge.py',1,true),'bridge path in command')
  truthy(capturedCommands[1]:find('Мост неожиданно остановился',1,true),'Russian crash fallback')
  truthy(hasLabel('Статус: запуск'),'active Russian status')
  truthy(hasLabel('Запуск фонового моста...'),'active Russian message')
  truthy(hasButton('Отменить задание'),'Russian cancel button')
  truthy(hasLabel('Не закрывайте это окно, если нужен автоимпорт. Закрытие окна не отменяет задание Studio.'),'Russian keep-open hint')

  -- Switch back to English while a request is active.
  ui.select={['Язык']='English'}
  frame()
  same(ui.chosen and ui.chosen.choice,'English','English option selected')
  same(extState.language,'en','English persisted')
  local request=fakeHome..'/Library/Application Support/YuE2 REAPER/requests/0123456789abcdef0123456789abcdef'
  same(readFile(request..'/lang.txt'),'en','active request language updated on switch')
  frame()  -- following frame renders every control in English
  truthy(hasLabel('Status: starting'),'active English status')
  truthy(hasLabel('Starting background bridge...'),'active English message')
  truthy(hasButton('Cancel job'),'English cancel button')

  -- Reload with saved Russian: first frame is Russian without rewriting state.
  extState.language='ru'; extState.setCount=nil; extState.persist=nil
  deferred=nil; mbCalls={}
  dofile('YuE2 REAPER.lua')
  same(#mbCalls,0,'reload should not show errors')
  frame()
  truthy(hasLabel('Статус: ожидание'),'reloaded Russian idle status')
  truthy(hasLabel('Нажмите «Проверить / запустить Studio», чтобы начать.'),'reloaded Russian initial message')
  same(combo('Язык') and combo('Язык').preview,'Русский','reloaded Russian language preview')
  same(extState.setCount,nil,'reload does not rewrite language')
  ui.select={['Сценарий']='Аудио в MIDI'}
  frame()
  same(combo(engineName).preview,loc.t('ru','engine_basic_pitch'),'saved engine restored')
  local restoredPitchBends
  for _,item in ipairs(ui.checks) do
    if item.label==loc.t('ru','bp_pitch_bends') then restoredPitchBends=item.value end
  end
  same(restoredPitchBends,false,'saved pitch-bend checkbox restored')
  same(writes.engine,1,'reload does not rewrite engine')
  same(writes.bp_pitchbends,1,'reload does not rewrite pitch bends')
  local taskName=loc.t('ru','transcription_task')
  ui.select={[taskName]=loc.t('ru','task_melody_chords')}
  ui.changeCheckbox={label=loc.t('ru','auto_import_midi'),value=false}
  frame()
  same(extState.workflow,'2','audio workflow saved')
  same(extState.transcription_task,'2','transcription task saved')
  same(extState.auto_import,'false','auto import preference saved')
  deferred=nil
  dofile('YuE2 REAPER.lua')
  frame()
  same(combo('Сценарий').preview,'Аудио в MIDI','audio workflow restored without reselection')
  same(combo(taskName).preview,loc.t('ru','task_melody_chords'),'transcription task restored')
  local restoredAuto
  for _,item in ipairs(ui.checks) do
    if item.label==loc.t('ru','auto_import_midi') then restoredAuto=item.value end
  end
  same(restoredAuto,false,'auto import preference restored')
end

local ok,err=xpcall(runTests,debug.traceback)
-- Cleanup: the fake HOME location is our temporary path.
os.execute,os.getenv=realExecute,realGetenv
if fakeHome then realExecute('rm -rf '..shellq(fakeHome)) end
if not ok then
  error(err)
end
print('Localization UI: '..checks..' checks PASS')
