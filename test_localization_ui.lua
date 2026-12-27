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
  local confirmationReply,confirmationMessage=7,nil
  local clock=100
  local nextGuid='0123456789abcdef0123456789abcdef'
  local coverFile=fakeHome..'/cover demo.wav'
  writeFile(coverFile,'fixture')
  local selectedItem={}
  local r={
    ImGui_GetBuiltinPath=function() return imguiDir end,
    GetExtState=getExt,
    SetExtState=setExt,
    MB=function(msg,title,kind)
      if kind==4 then confirmationMessage=msg; return confirmationReply end
      mbCalls[#mbCalls+1]={msg=msg,title=title,kind=kind}
      return 0
    end,
    time_precise=function() return clock end,
    genGuid=function() return nextGuid end,
    GetUserFileNameForRead=function() return true,coverFile end,
    CountSelectedMediaItems=function() return 1 end,
    GetSelectedMediaItem=function() return selectedItem end,
    GetActiveTake=function(item) return item end,
    TakeIsMIDI=function() return false end,
    GetMediaItemTake_Source=function() return coverFile end,
    GetMediaSourceParent=function() return nil end,
    GetMediaSourceFileName=function(path) return path end,
    GetMediaItemTakeInfo_Value=function(_,key) return ({D_STARTOFFS=1.5,D_PLAYRATE=1,D_PITCH=0,I_CHANMODE=0})[key] end,
    GetMediaItemInfo_Value=function(_,key) return ({D_POSITION=5,D_LENGTH=3})[key] end,
    GetMediaSourceLength=function() return 10,false end,
    GetTakeNumStretchMarkers=function() return 0 end,
    GetTakeName=function() return 'Selected phrase' end,
    RecursiveCreateDirectory=function(path)
      realExecute('mkdir -p '..shellq(path))
      return 0
    end,
    EnumProjects=function() return 1 end,
    GetCursorPositionEx=function() return 0 end,
    defer=function(fn) deferred=fn end,
  }
  _G.reaper=r

  local ui={select={},labels={},buttons={},combos={},sliders={},inputs={},checks={},width=820,tableStack={},colors={},colorStack={},fontStack={}}
  local defaultFont={size=14}
  local function currentFont() return ui.fontStack[#ui.fontStack] or defaultFont end
  local I={
    Cond_FirstUseEver=1,
    CreateContext=function(name) same(name,'YuE2 REAPER MLX','context name'); return {} end,
    SetNextWindowSize=function(_,w,h) ui.nextWindowSize={w,h} end,
    SetNextWindowPos=function(_,x,y) ui.nextWindowPos={x,y} end,
    Begin=function(ctx,title,open)
      ui.windowTitle=title; ui.titlebarFontSize=currentFont().size
      return not ui.collapsed,true
    end,
    GetFont=function() return currentFont() end,
    GetFontSize=function() return currentFont().size end,
    CreateFont=function(_,size) return {size=size} end,
    Attach=function() end,
    PushFont=function(_,font) ui.fontStack[#ui.fontStack+1]=font end,
    PopFont=function() truthy(#ui.fontStack>0,'font stack balanced'); table.remove(ui.fontStack) end,
    GetWindowSize=function() return ui.width,920 end,
    Dummy=function() end,
    End=function() end,
    Text=function(ctx,text) ui.labels[#ui.labels+1]=tostring(text) end,
    TextWrapped=function(ctx,text) ui.labels[#ui.labels+1]=tostring(text) end,
    SetClipboardText=function(_,text) ui.clipboard=text end,
    Separator=function() ui.renderOrder[#ui.renderOrder+1]='separator' end,
    SameLine=function() end,
    BeginDisabled=function() ui.disabledDepth=(ui.disabledDepth or 0)+1 end,
    EndDisabled=function() truthy(ui.disabledDepth>0,'disabled stack balanced'); ui.disabledDepth=ui.disabledDepth-1 end,
    Button=function(ctx,label,w,h)
      ui.bodyFontSize=currentFont().size
      local preview,id=label:match('^(.-)###select_(.+)$')
      if id then
        preview=preview:gsub('  ▾$','')
        ui.lastButton=id
        ui.renderOrder[#ui.renderOrder+1]=id
        local cell=ui.tableStack[#ui.tableStack]
        ui.combos[#ui.combos+1]={label=id,preview=preview,height=h,tableId=cell and cell.id,cell=cell and cell.cell}
        return ui.select[id]~=nil
      end
      local action=label:match('###action_(.+)$')
      if action then label=action end
      ui.lastButton=label
      ui.renderOrder[#ui.renderOrder+1]=label
      ui.buttons[#ui.buttons+1]=label
      if h==36 then ui.primaryButtons[#ui.primaryButtons+1]={label=label,width=w,height=h,disabled=(ui.disabledDepth or 0)>0,color=ui.colors[3]} end
      if ui.clickButton==label and (ui.disabledDepth or 0)==0 then ui.clickButton=nil; ui.clickConsumed=true; return true end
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
    GetItemRectMin=function() local rect=ui.rect or {120,200,320,228}; return rect[1],rect[2] end,
    GetItemRectMax=function() local rect=ui.rect or {120,200,320,228}; return rect[3],rect[4] end,
    GetWindowViewport=function() return {} end,
    Viewport_GetWorkPos=function() return 100,100 end,
    Viewport_GetWorkSize=function() return 900,700 end,
    GetTextLineHeightWithSpacing=function() return 23 end,
    GetFrameHeight=function() return 28 end,
    GetWindowDrawList=function() return {} end,
    DrawList_AddLine=function(_,x1,y1,x2,y2,color)
      local list=ui.drawLines[ui.lastButton] or {}
      list[#list+1]={x1,y1,x2,y2,color}; ui.drawLines[ui.lastButton]=list
    end,
    AlignTextToFramePadding=function() ui.alignedLabels=(ui.alignedLabels or 0)+1 end,
    OpenPopup=function(_,id) ui.openPopup=id end,
    IsPopupOpen=function(_,id) return ui.openPopup==id end,
    BeginPopup=function(_,id)
      local label=id:gsub('^##options_','')
      ui.activeCombo={label=label,choice=ui.select[label]}
      ui.popupRect={x=ui.nextWindowPos[1],y=ui.nextWindowPos[2],w=ui.nextWindowSize[1],h=ui.nextWindowSize[2]}
      return true
    end,
    EndPopup=function() ui.activeCombo=nil; ui.openPopup=nil end,
    SliderInt=function(ctx,label,value,min,max)
      local cell=ui.tableStack[#ui.tableStack]
      ui.sliders[#ui.sliders+1]={label=label,value=value,tableId=cell and cell.id,cell=cell and cell.cell}
      return false,value
    end,
    InputText=function(ctx,label,value)
      ui.inputs[#ui.inputs+1]={label=label,value=value}
      return false,value
    end,
    InputTextMultiline=function(ctx,label,text,w,h)
      local cell=ui.tableStack[#ui.tableStack]
      ui.inputs[#ui.inputs+1]={label=label,value=text,width=w,height=h,tableId=cell and cell.id,cell=cell and cell.cell}
      if ui.editMultiline and ui.editMultiline[label]~=nil then
        local value=ui.editMultiline[label]; ui.editMultiline[label]=nil
        return true,value
      end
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
    ProgressBar=function(_,fraction,w,h,label) ui.progressLabel=label end,
    GetContentRegionAvail=function()
      local t=ui.tableStack[#ui.tableStack]
      return t and t.width/t.count or ui.width-24
    end,
    BeginTable=function(_,id,count)
      if ui.skipTable==id then return false end
      local parent=ui.tableStack[#ui.tableStack]
      local width=parent and parent.width/parent.count or ui.width-24
      ui.tables[id]=count; ui.tableStack[#ui.tableStack+1]={width=width,count=count,id=id,cell=0}
      return true
    end,
    TableNextColumn=function()
      truthy(#ui.tableStack>0,'table column inside table')
      local t=ui.tableStack[#ui.tableStack]; t.cell=t.cell+1
    end,
    TableSetupColumn=function() truthy(#ui.tableStack>0,'table setup inside table') end,
    EndTable=function() truthy(#ui.tableStack>0,'table stack balanced'); table.remove(ui.tableStack) end,
    SetNextItemWidth=function() end,
    Col_WindowBg=1,Col_Text=2,Col_Button=3,Col_ButtonHovered=4,Col_ButtonActive=5,
    Col_SliderGrab=6,Col_SliderGrabActive=7,
    PushStyleColor=function(_,index,value)
      ui.colors[index]=value; ui.colorStack[#ui.colorStack+1]=index
    end,
    PopStyleColor=function(_,count)
      truthy(#ui.colorStack>=count,'color stack balanced')
      for i=1,count do table.remove(ui.colorStack) end
    end,
    GetTextLineHeight=function() return 16 end,
    CalcTextSize=function(ctx,text) return (utf8.len(tostring(text)) or #tostring(text))*7 end,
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
    ui.tables={}; ui.colors={}; ui.renderOrder={}; ui.progressLabel=nil
    ui.alignedLabels=0
    ui.drawLines={}
    ui.primaryButtons={}
    ui.chosen=nil; ui.clickConsumed=false; mbCalls={}
    truthy(deferred~=nil,'main script did not defer loop')
    local fn=deferred; deferred=nil
    fn()
    ui.select={}; ui.clickButton=nil
    truthy(#mbCalls==0,'frame error: '..tostring(mbCalls[1] and (mbCalls[1].msg..' / '..tostring(mbCalls[1].title))))
    truthy(deferred~=nil,'loop was not rescheduled')
    same(#ui.tableStack,0,'no leaked tables')
    same(#ui.colorStack,0,'no leaked colors')
    same(#ui.fontStack,0,'no leaked fonts')
    same(ui.disabledDepth or 0,0,'no leaked disabled blocks')
    same(#ui.primaryButtons,ui.collapsed and 0 or 1,'exactly one primary action')
    if not ui.collapsed then same(ui.primaryButtons[1].width,-1,'primary action full width') end
  end

  -- First run: default English, no saved language.
  dofile('YuE2 REAPER.lua')
  same(#mbCalls,0,'startup should not show errors')
  truthy(deferred~=nil,'loop deferred at startup')
  frame()
  same(ui.windowTitle,'YuE2 REAPER MLX','window title')
  same(ui.titlebarFontSize,19,'native titlebar controls use larger font')
  same(ui.bodyFontSize,14,'body buttons keep default font size')
  ui.collapsed=true
  frame()
  same(ui.titlebarFontSize,19,'collapsed titlebar retains enlarged font')
  ui.collapsed=false
  frame()
  same(ui.bodyFontSize,14,'expanded body retains normal font')
  truthy(hasLabel('Apple Silicon | M1 16 GB profile | localhost:8765'),'English subtitle')
  truthy(hasLabel('Status: idle'),'English idle status')
  truthy(hasLabel('Check / start Studio to begin.'),'English initial message')
  truthy(hasButton('Check / start Studio'),'English check button')
  truthy(hasButton('Studio in browser'),'English Studio button')
  truthy(hasButton('Tracks folder'),'English tracks folder button')
  truthy(hasButton('Generate'),'English generate button')
  truthy(hasButton('Recover / monitor job'),'English recover button')
  same(combo('Language').preview,'English','English language preview')
  same(combo('Theme').preview,'Midnight Cyan','default reference-inspired theme')
  same(ui.tables['##header'],3,'title, language and theme in one row')
  same(combo('Language').tableId,'##header','language in header row')
  same(combo('Theme').tableId,'##header','theme in header row')
  same(combo('Language').cell,2,'language cell')
  same(combo('Theme').cell,3,'theme adjacent to language')
  local arrow=ui.drawLines['Workflow']
  same(#arrow,2,'select arrow is drawn separately from preview')
  same(arrow[1][1],303,'arrow at right end of field')
  same(arrow[1][3],307,'arrow center near right edge')
  truthy(arrow[1][4]>arrow[1][2],'arrow points down')
  for _,label in ipairs({'Check / start Studio','Studio in browser','Tracks folder','Generate','Recover / monitor job'}) do
    truthy(ui.drawLines[label] and #ui.drawLines[label]>0,'vector icon for '..label)
  end
  local iconRight=0
  for _,line in ipairs(ui.drawLines['Generate']) do iconRight=math.max(iconRight,line[1],line[3]) end
  local textStart=math.max(120+10,120+(200-(5+#'Generate')*7)/2)+5*7
  truthy(math.abs(textStart-(iconRight+.7)-4)<.001,'4px between visible icon stroke and text')
  for _,item in ipairs(ui.combos) do same(item.height,28,'uniform select height: '..item.label) end
  truthy(ui.alignedLabels>=#ui.combos,'labels aligned to shared frame padding')
  same(ui.colors[I.Col_WindowBg],0x0B121AFF,'midnight window background')
  same(ui.colors[I.Col_SliderGrabActive],ui.colors[I.Col_SliderGrab],'active slider retains theme accent')
  same(ui.tables['##create_selectors'],4,'four columns at normal width')
  same(ui.tables['##create_content'],2,'prompt and lyrics side by side')
  same(combo('Workflow').preview,'Create','English workflow preview')
  same(combo('Output mode').preview,'MIDI only (early stop)','English output preview')
  same(combo('Generation').preview,'Fast','English generation preview')
  same(combo('ABC planning').preview,'Full','English ABC preview')
  same(combo('Low Memory (Studio global)').preview,'On','English low memory preview')
  same(extState.setCount,nil,'no language write before selection')
  same(next(writes),nil,'opening UI does not rewrite defaults')
  frame()
  same(next(writes),nil,'idle redraw does not write settings')
  ui.width=430
  frame()
  same(ui.tables['##create_selectors'],2,'selectors wrap on narrow window')
  same(ui.tables['##create_content'],nil,'prompt and lyrics stack on narrow window')
  same(ui.tables['##header_preferences'],2,'language and theme remain adjacent on narrow window')
  same(combo('Language').tableId,'##header_preferences','narrow language row')
  same(combo('Theme').tableId,'##header_preferences','narrow theme row')
  truthy(hasButton('Generate'),'primary action remains available at narrow width')
  ui.width=820
  ui.select={['Theme']='Amethyst'}
  frame()
  same(extState.theme,'3','theme persisted')
  same(ui.popupRect.x,120,'popup anchored to field left edge')
  same(ui.popupRect.y,230,'popup anchored below field')
  same(ui.popupRect.w,200,'popup does not shrink below field width')
  ui.rect={880,730,1080,758}
  ui.select={['Theme']='Amethyst'}
  frame()
  same(ui.popupRect.x,800,'popup clamped to right viewport edge')
  same(ui.popupRect.y,637,'popup placed above field near bottom edge')
  ui.rect=nil
  frame()
  same(ui.colors[I.Col_WindowBg],0x171424FF,'amethyst theme applied')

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
  truthy(combo('Режим вывода').preview:find('Только MIDI',1,true),'Russian output preview')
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
  truthy(hasButton('Скопировать ошибку'),'validation offers copy error')
  local validationMessage
  for _,label in ipairs(ui.labels) do if label:find('Сначала выберите аудио',1,true) then validationMessage=label end end
  ui.clickButton='Скопировать ошибку'
  frame()
  same(ui.clipboard,validationMessage,'copy exact validation error')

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
  frame()
  truthy(hasButton('Отменить задание'),'Russian cancel button')
  truthy(not hasButton('Сгенерировать'),'cancel replaces generate')
  same(ui.primaryButtons[1].label,'Отменить задание','cancel is primary action')
  same(ui.primaryButtons[1].disabled,false,'cancel remains clickable during disabled settings')
  same(ui.primaryButtons[1].color,0xA43E47FF,'distinct cancel background')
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

  writeFile(request..'/state.txt','state=running\nmessage=Processing fixture\nfraction=0.42\njob=test-job\n')
  clock=clock+1
  ui.clickButton='Copy status'
  frame()
  same(ui.clipboard,'Status: running\nStage 42%\nJob: test-job\nRequest: 0123456789abcdef0123456789abcdef\nProcessing fixture','copy complete English diagnostics')
  same(ui.progressLabel,'42%','English progress bar displays only the percentage')
  truthy(hasButton('Copy message'),'normal progress offers copy message')
  truthy(not hasButton('Copy error'),'normal progress is not an error')
  ui.clickButton='Copy message'
  frame()
  same(ui.clipboard,'Processing fixture','copy exact normal message')

  -- Reload with saved Russian while the worker is still active.
  extState.language='ru'; extState.setCount=nil; extState.persist=nil
  deferred=nil; mbCalls={}
  dofile('YuE2 REAPER.lua')
  same(#mbCalls,0,'reload should not show errors')
  frame()
  same(ui.progressLabel,'42%','Russian progress bar displays only the percentage')
  truthy(hasLabel('Статус: выполняется'),'reloaded request is monitored')
  truthy(hasLabel(loc.t('ru','resumed_request')),'Russian restored-request hint')
  truthy(hasButton('Отменить задание'),'reloaded request can be cancelled')
  same(#capturedCommands,1,'reload does not launch another worker')
  ui.clickButton='Скопировать статус'
  frame()
  same(ui.clipboard,'Статус: выполняется\nЭтап 42%\nЗадание: test-job\nЗапрос: 0123456789abcdef0123456789abcdef\nProcessing fixture','copy restored request in Russian')
  ui.clickButton='Отменить задание'
  frame()
  same(readFile(request..'/cancel'),'1','cancel marker belongs to current request')
  ui.clickButton='Скопировать статус'
  frame()
  truthy(hasLabel('Статус: отменяется'),'Russian cancellation status')
  truthy(not hasButton('Отменить задание'),'cancel cannot be clicked again')
  same(ui.primaryButtons[1].label,'Отменяется...','waiting uses same primary action')
  same(ui.primaryButtons[1].disabled,true,'waiting button disabled')
  truthy(ui.clipboard:find('Статус: отменяется',1,true),'copied status reflects cancellation')
  -- Finish the previous request and verify idle preferences on a fresh launch.
  writeFile(request..'/state.txt','state=error\nmessage=Worker error fixture\n')
  clock=clock+1
  frame()
  same(extState.pending_request,'','terminal request cleared')
  same(ui.primaryButtons[1].label,'Сгенерировать','start returns after completion')
  same(ui.primaryButtons[1].disabled,false,'start available again')
  truthy(hasButton('Скопировать ошибку'),'worker error offers copy error')
  ui.clickButton='Скопировать ошибку'
  frame()
  same(ui.clipboard,'Worker error fixture','copy exact worker error')
  ui.clickButton='Скопировать статус'
  frame()
  same(ui.clipboard,'Статус: ошибка\nЗадание: test-job\nЗапрос: 0123456789abcdef0123456789abcdef\nWorker error fixture','copy error diagnostics without stale progress')
  deferred=nil
  dofile('YuE2 REAPER.lua')
  frame()
  truthy(hasLabel('Статус: ожидание'),'reloaded Russian idle status')
  truthy(hasLabel('Нажмите «Проверить / запустить Studio», чтобы начать.'),'reloaded Russian initial message')
  same(combo('Язык') and combo('Язык').preview,'Русский','reloaded Russian language preview')
  same(combo('Тема').preview,'Amethyst','saved theme restored')
  same(ui.colors[I.Col_WindowBg],0x171424FF,'saved theme color restored')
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
  -- Separation's formerly native I.Combo controls use the same popup now.
  ui.select={['Сценарий']=loc.t('ru','wf_stems')}
  frame()
  ui.select={split_model='htdemucs_6s',split_stems='2',split_two_stems='guitar + no_guitar'}
  frame()
  same(extState.split_model,'3','anchored separator model selection')
  same(extState.split_stems,'2','anchored separator count selection')
  same(extState.split_two_stems,'guitar','anchored separator target selection')
  same(combo('split_model').height,combo('split_stems').height,'separator select heights match')
  ui.select={['Сценарий']=loc.t('ru','wf_split')}
  frame()
  same(ui.tables['##transcribe_options'],4,'Split mix to MIDI has four columns')
  for index,label in ipairs({loc.t('ru','split_source'),taskName,engineName}) do
    local item=assert(combo(label),'missing split MIDI control '..label)
    same(item.tableId,'##transcribe_options','split MIDI same row: '..label)
    same(item.cell,index,'split MIDI column: '..label)
    same(item.height,28,'split MIDI uniform height: '..label)
  end
  local ram
  for _,slider in ipairs(ui.sliders) do if slider.label=='##'..loc.t('ru','ram_budget') then ram=slider end end
  truthy(ram,'RAM budget rendered')
  same(ram.tableId,'##transcribe_options','RAM in same row as selects')
  same(ram.cell,4,'RAM in fourth column')

  -- Cover is a native generation workflow, independent of the MIDI transcription task.
  ui.select={['Сценарий']=loc.t('ru','wf_cover')}
  frame()
  same(combo('Режим вывода').preview,loc.t('ru','out_audio'),'Cover defaults to audio')
  truthy(combo('Планирование ABC')==nil,'Cover uses native transcription task, not Create ABC control')
  same(combo(taskName).preview,loc.t('ru','task_melody_chords'),'Cover default melody and chords')
  local function coverField(id)
    for _,field in ipairs(ui.inputs) do if field.label==id then return field end end
  end
  truthy(hasLabel(loc.t('ru','cover_style')),'Cover style label visible')
  truthy(hasLabel(loc.t('ru','cover_lyrics')),'Cover lyrics label visible')
  same(ui.tables['##cover_content'],2,'dedicated Cover text columns')
  same(coverField('##cover_style').height,185,'Cover style editor full height')
  same(coverField('##cover_lyrics').height,185,'Cover lyrics editor full height')
  same(coverField('##cover_style').cell,1,'Cover style left')
  same(coverField('##cover_lyrics').cell,2,'Cover lyrics right')
  ui.width=430; frame()
  truthy(coverField('##cover_style') and coverField('##cover_lyrics'),'Cover text fields stacked on narrow window')
  same(coverField('##cover_style').tableId,nil,'narrow style field outside table')
  ui.width=820; ui.skipTable='##cover_content'; frame()
  truthy(coverField('##cover_style') and coverField('##cover_lyrics'),'Cover falls back to visible fields if table unavailable')
  ui.skipTable=nil
  ui.editMultiline={['##cover_style']='original cinematic ambient style',['##cover_lyrics']='[Verse]\nA test line'}
  frame()
  ui.clickButton=loc.t('ru','create_cover')
  frame()
  same(#capturedCommands,1,'Cover rejects missing source')
  ui.clickButton=loc.t('ru','choose_audio_file')
  frame()
  ui.select={[taskName]=loc.t('ru','task_full')}
  frame()
  ui.select={[loc.t('ru','cover_melody')]=loc.t('ru','cover_continue')}
  frame()
  same(combo(taskName).preview,loc.t('ru','task_melody_chords'),'continue switches incompatible full task')
  ui.select={[taskName]=loc.t('ru','task_vocal_melody')}
  frame()
  nextGuid='coverfile'
  ui.clickButton=loc.t('ru','create_cover')
  frame()
  same(#capturedCommands,2,'Cover launches native worker')
  local coverRequest=root..'/requests/coverfile'
  truthy(capturedCommands[2]:find("'cover'",1,true),'Cover worker action')
  same(readFile(coverRequest..'/sources.txt'),'cover demo.wav\t'..coverFile..'\t0.000000000\t0.000000000\t0.000000000','whole file source manifest')
  same(readFile(coverRequest..'/cover_mode.txt'),'continue','native continuation mode')
  same(readFile(coverRequest..'/cover_task.txt'),'melody-vocal','native task key')
  same(readFile(coverRequest..'/output.txt'),'audio','native audio output')
  truthy(readFile(coverRequest..'/style.txt'):find('original cinematic ambient style',1,true),'edited Cover style passed to bridge')
  same(readFile(coverRequest..'/lyrics.txt'),'[Verse]\nA test line','edited Cover lyrics passed to bridge')
  same(extState.cover_task,'2','Cover task saved independently')
  same(extState.transcription_task,'2','existing transcription preference unchanged')
  writeFile(coverRequest..'/state.txt','state=cancelled\n')
  clock=clock+1; frame()
  ui.select={[loc.t('ru','split_source')]=loc.t('ru','split_source_item'),['Режим вывода']=loc.t('ru','out_both')}
  frame()
  nextGuid='coveritem'
  ui.clickButton=loc.t('ru','create_cover')
  frame()
  same(readFile(root..'/requests/coveritem/sources.txt'),'Selected phrase\t'..coverFile..'\t1.500000000\t3.000000000\t5.000000000','item crop manifest')
  same(readFile(root..'/requests/coveritem/output.txt'),'both','Cover audio and MIDI output')

  writeFile(root..'/requests/coveritem/state.txt','state=cancelled\n')
  clock=clock+1; frame()
  ui.select={['Сценарий']=loc.t('ru','wf_hum')}
  frame()
  same(combo('Режим вывода').preview,loc.t('ru','out_audio'),'Hum output independent from Cover')
  same(combo(loc.t('ru','split_source')).preview,loc.t('ru','split_source_file'),'Hum source independent from Cover')
  same(combo(loc.t('ru','cover_melody')).preview,loc.t('ru','hum_continue'),'Hum continuation default')
  truthy(combo(taskName)==nil,'Hum uses its own melody modes instead of Cover task')
  same(ui.tables['##hum_content'],2,'Hum has separate style and lyrics columns')
  truthy(coverField('##hum_style') and coverField('##hum_lyrics'),'Hum text fields visible')
  truthy(hasButton('[Solo]'),'Hum includes Solo tag button')
  ui.clickButton=loc.t('ru','create_hum'); frame()
  same(#capturedCommands,3,'Hum rejects missing source')
  ui.clickButton=loc.t('ru','choose_audio_file'); frame()
  ui.editMultiline={['##hum_style']='original ambient arrangement',['##hum_lyrics']='[Intro]\n[Verse]'}
  frame()
  nextGuid='humfile'
  ui.clickButton=loc.t('ru','create_hum'); frame()
  same(#capturedCommands,4,'Hum launches native worker')
  local humRequest=root..'/requests/humfile'
  truthy(capturedCommands[4]:find("'hum'",1,true),'Hum worker action')
  same(readFile(humRequest..'/hum_melody.txt'),'continue','Hum continuation API key')
  same(readFile(humRequest..'/sources.txt'),'cover demo.wav\t'..coverFile..'\t0.000000000\t0.000000000\t0.000000000','Hum file manifest')
  same(readFile(humRequest..'/output.txt'),'audio','Hum audio output')
  truthy(readFile(humRequest..'/style.txt'):find('original ambient arrangement',1,true),'Hum style sent')
  same(readFile(humRequest..'/lyrics.txt'),'[Intro]\n[Verse]','Hum lyrics sent')
  writeFile(humRequest..'/state.txt','state=cancelled\n'); clock=clock+1; frame()
  ui.select={[loc.t('ru','split_source')]=loc.t('ru','split_source_item'),[loc.t('ru','cover_melody')]=loc.t('ru','hum_whole'),['Режим вывода']=loc.t('ru','out_both')}
  frame()
  nextGuid='humitem'
  ui.clickButton=loc.t('ru','create_hum'); frame()
  same(readFile(root..'/requests/humitem/sources.txt'),'Selected phrase\t'..coverFile..'\t1.500000000\t3.000000000\t5.000000000','Hum selected item crop')
  same(readFile(root..'/requests/humitem/hum_melody.txt'),'hum_only','Hum whole-melody API key')
  same(readFile(root..'/requests/humitem/output.txt'),'both','Hum audio and MIDI output')
  same(extState.hum_melody,'2','Hum mode persisted')
  same(extState.cover_task,'2','Cover task unchanged')
  same(extState.cover_mode,'2','Cover mode unchanged')

  -- A real recipe-shaped cache, refreshed by a successful read-only request.
  writeFile(root..'/requests/humitem/state.txt','state=cancelled\n')
  clock=clock+1; frame()
  ui.select={['Сценарий']=loc.t('ru','wf_create')}; frame()
  nextGuid='umscatalog'
  ui.clickButton=loc.t('ru','ums_catalogue'); frame()
  truthy(capturedCommands[#capturedCommands]:find("'ums_catalogue'",1,true),'catalog refresh action')
  writeFile(root..'/ums_profiles.tsv',
    'hotstep\tflash-q4\tace_music\tACE Music V1 Flash\tHOT-Step\tQ4\t1\t1\t0\n'..
    'audio.cpp\tflash-q8\tace_music\tACE Music V1 Flash\taudio.cpp\tQ8\t0\t1\t1073741824\n')
  writeFile(root..'/requests/umscatalog/state.txt','state=done\nmessage=OK\nums_catalogue=1\n')
  clock=clock+1; frame()
  same(combo(loc.t('ru','ums_model')).preview,'YuE2 (MLX)','legacy generation stays default')
  ui.select={[loc.t('ru','ums_model')]='ACE Music V1 Flash'}; frame()
  same(extState.ums_selected,'hotstep/flash-q4','selected exact UMS pair')
  truthy(hasLabel(loc.t('ru','ums_installed')),'installed state from snapshot')
  ui.select={[loc.t('ru','ums_variant')]='audio.cpp / Q8'}; frame()
  same(extState.ums_selected,'audio.cpp/flash-q8','variant selection persisted by stable IDs')
  truthy(hasLabel(loc.t('ru','ums_not_installed')),'missing weights status')
  truthy(hasLabel('1.00'),'missing download size')
  local commandsBefore=#capturedCommands
  ui.clickButton=loc.t('ru','generate'); frame()
  same(#capturedCommands,commandsBefore,'UMS selection cannot silently generate with MLX')
  dofile('YuE2 REAPER.lua'); frame()
  same(combo(loc.t('ru','ums_model')).preview,'ACE Music V1 Flash','model restored on reopen')
  same(combo(loc.t('ru','ums_variant')).preview,'audio.cpp / Q8','variant restored on reopen')

  truthy(hasButton(loc.t('ru','ums_download')),'download is available for missing weights')
  local function check_model_toolbar_order()
    local positions={}
    for index,label in ipairs(ui.renderOrder) do
      if label~='separator' then positions[label]=index end
    end
    local model,variant,download,workflow=positions[loc.t('ru','ums_model')],
      positions[loc.t('ru','ums_variant')],positions[loc.t('ru','ums_download')],positions[loc.t('ru','workflow')]
    truthy(positions[loc.t('ru','open_tracks_folder')]<model,'model below toolbar')
    local topDivider=false
    for index=positions[loc.t('ru','open_tracks_folder')]+1,model-1 do
      if ui.renderOrder[index]=='separator' then topDivider=true end
    end
    truthy(topDivider,'divider between toolbar and model manager')
    truthy(model<variant and variant<download and download<workflow,'model, variant, download before workflow')
    local divider=false
    for index=download+1,workflow-1 do if ui.renderOrder[index]=='separator' then divider=true end end
    truthy(divider,'divider between model manager and workflow')
  end
  check_model_toolbar_order()
  ui.select={[loc.t('ru','workflow')]=loc.t('ru','wf_stems')}; frame()
  check_model_toolbar_order()
  ui.select={[loc.t('ru','workflow')]=loc.t('ru','wf_create')}; frame()
  check_model_toolbar_order()
  commandsBefore=#capturedCommands
  ui.clickButton=loc.t('ru','ums_download'); frame()
  same(#capturedCommands,commandsBefore,'declining install does not launch worker')
  truthy(confirmationMessage:find('1.00',1,true),'confirmation includes download size')
  confirmationReply=6
  nextGuid='umsinstall'
  ui.clickButton=loc.t('ru','ums_download'); frame()
  same(#capturedCommands,commandsBefore+1,'confirmed install launches one worker')
  local installRequest=root..'/requests/umsinstall'
  same(readFile(installRequest..'/ums_engine.txt'),'audio.cpp','download exact selected engine')
  same(readFile(installRequest..'/ums_model.txt'),'flash-q8','download exact selected model')
  truthy(capturedCommands[#capturedCommands]:find("'ums_install'",1,true),'download action')
  writeFile(installRequest..'/state.txt','state=running\nmessage=Downloading\nfraction=0.25\n')
  clock=clock+1; frame()
  truthy(hasLabel('25%') or hasLabel('Downloading'),'download status shown')
  same(ui.primaryButtons[1].label,loc.t('ru','cancel_job'),'download can be cancelled')
  ui.clickButton=loc.t('ru','cancel_job'); frame()
  same(readFile(installRequest..'/cancel'),'1','download receives cancel marker')
  writeFile(installRequest..'/state.txt','state=cancelled\nmessage=Cancelled\nums_catalogue=1\n')
  clock=clock+1; frame()
  truthy(hasButton(loc.t('ru','ums_download')),'cancelled model can be retried')
  ui.select={[loc.t('ru','ums_model')]='YuE2 (MLX)'}; frame()
  same(extState.ums_selected,'mlx','explicit return to legacy')

  -- The extended catalogue is view-only until classic install routes are connected.
  writeFile(root..'/ums_profiles.tsv',
    'hotstep\tflash-q4\tace_music\tACE Music V1 Flash\tHOT-Step\tQ4\t1\t1\t0\n'..
    'acestep-cpp\tturbo-q8\tace_step\tACE-Step\tACE-Step native\tTurbo Q8\t1\t1\t0\tcatalogue\n'..
    'audio.cpp\tstable_audio\tstable_audio\tStable Audio 3\taudio.cpp\tSmall Music\t0\t1\t1073741824\tcatalogue\n')
  dofile('YuE2 REAPER.lua'); frame()
  ui.select={[loc.t('ru','ums_model')]='ACE-Step'}; frame()
  same(extState.ums_selected,'acestep-cpp/turbo-q8','classic installed model selection')
  truthy(hasLabel(loc.t('ru','ums_installed')),'classic installed status')
  ui.select={[loc.t('ru','ums_model')]='Stable Audio 3'}; frame()
  same(extState.ums_selected,'audio.cpp/stable_audio','classic missing model selection')
  truthy(hasLabel(loc.t('ru','ums_not_ready')),'classic missing status')
  truthy(hasLabel(loc.t('ru','ums_classic_pending')),'classic route limitation visible')
  truthy(not hasButton(loc.t('ru','ums_download')),'no unsafe classic recipe install')
end

local ok,err=xpcall(runTests,debug.traceback)
-- Cleanup: the fake HOME location is our temporary path.
os.execute,os.getenv=realExecute,realGetenv
if fakeHome then realExecute('rm -rf '..shellq(fakeHome)) end
if not ok then
  error(err)
end
print('Localization UI: '..checks..' checks PASS')
