-- Localization tables, placeholders, state labels and main-script key coverage.
local loc=dofile('localization.lua')
local checks=0
local function same(a,b,msg)
  checks=checks+1
  if a~=b then error((msg or '')..': '..tostring(a)..' ~= '..tostring(b),2) end
end
local function truthy(value,msg)
  checks=checks+1
  if not value then error(msg or 'assertion failed',2) end
end

same(loc.defaultLanguage,'en','default language')
same(#loc.languages,2,'language count')
same(loc.languages[1].code,'en','language 1 code')
same(loc.languages[1].name,'English','language 1 name')
same(loc.languages[2].code,'ru','language 2 code')
same(loc.languages[2].name,'Русский','language 2 name')

for _,code in ipairs({'en','EN','en-US','en_US','English','Английский',''}) do
  same(loc.normalize(code),'en','normalize '..code)
end
for _,code in ipairs({'ru','RU','ru-RU','ru_RU','russian','Русский','русский'}) do
  same(loc.normalize(code),'ru','normalize '..code)
end
same(loc.normalize(nil),'en','normalize nil')
same(loc.normalize(42),'en','normalize number')
same(loc.normalize('de'),'en','unknown language')
same(loc.normalize('  ru  '),'ru','whitespace')
same(loc.load('ru'),'ru','load saved ru')
same(loc.load(''),'en','load empty')
same(loc.load(false),'en','load false')
same(loc.index('ru'),2,'index ru')
same(loc.index('de'),1,'index fallback')

-- Both languages must contain the same non-empty keys with matching
-- placeholders, and every placeholder must be substituted.
local en,ru=loc.translations.en,loc.translations.ru
local count,ruCount=0,0
for key,template in pairs(en) do
  count=count+1
  truthy(type(template)=='string' and template:match('%S'),'en value '..key)
  local other=ru[key]
  truthy(type(other)=='string' and other:match('%S'),'ru value '..key)
  local names={}
  for name in template:gmatch('{([%w_]+)}') do names[name]=true end
  for name in other:gmatch('{([%w_]+)}') do truthy(names[name],'ru placeholder parity '..key..' '..name) end
  for name in pairs(names) do truthy(other:match('{'..name..'}'),'ru missing placeholder '..key..' '..name) end
  local vars={}
  for name in pairs(names) do vars[name]='X' end
  truthy(not loc.t('en',key,vars):match('{[%w_]+}'),'en unresolved '..key)
  truthy(not loc.t('ru',key,vars):match('{[%w_]+}'),'ru unresolved '..key)
end
for _ in pairs(ru) do ruCount=ruCount+1 end
truthy(count>100,'translation table size')
same(ruCount,count,'same key count')

same(loc.t('en','err_title'),'YuE2 REAPER error','en title')
same(loc.t('ru','err_title'),'Ошибка YuE2 REAPER','ru title')
same(loc.t('ru','missing_key_xyz'),'missing_key_xyz','unknown key')
same(loc.t('ru','status_line',{state='готово'}),'Статус: готово','status format')
same(loc.t('en','status_line',{state='done'}),'Status: done','status en format')
same(loc.t('ru','selected_audio_items',{count=3}),'Выбрано аудиоэлементов: 3','count format')
same(loc.t('en','midi_ready',{tracks=4}),'MIDI ready | 4 note tracks','midi ready en')
same(loc.t('ru','midi_ready',{tracks=4}),'MIDI готов | дорожек с нотами: 4','midi ready ru')
same(loc.t('ru','audio_error',{message='Файл не найден'}),'Ошибка аудио: Файл не найден','error format')
local saved=ru.err_title
ru.err_title=nil
same(loc.t('ru','err_title'),'YuE2 REAPER error','fallback to en')
ru.err_title=saved

for state,key in pairs({
  idle='state_idle', starting='state_starting', running='state_running',
  downloading='state_downloading', submitting='state_submitting',
  checked='state_checked', done='state_done', failed='state_failed',
  cancelled='state_cancelled', error='state_error',
  reconnecting='state_reconnecting', queued='state_queued',
}) do
  same(loc.state_label('en',state),en[key],'state en '..state)
  same(loc.state_label('ru',state),ru[key],'state ru '..state)
end
same(loc.state_label('ru','mystery'),'mystery','unknown state')

same(loc.bool('en','True'),'True','bool en true')
same(loc.bool('en','False'),'False','bool en false')
same(loc.bool('ru','True'),'Да','bool ru true')
same(loc.bool('ru','False'),'Нет','bool ru false')
same(loc.bool('ru',true),'Да','bool ru boolean true')
same(loc.bool('ru',false),'Нет','bool ru boolean false')
same(loc.bool('ru',nil),'Нет','bool ru nil')
same(loc.t('ru','checked_suffix',{low=loc.bool('ru','True'),budget='8.0',api='0.1.0'}),
  ' | Low Memory: Да | Бюджет: 8.0 GiB | API: 0.1.0','checked suffix ru')

-- Every translation key referenced by the main script must exist in both tables.
local sourceFile=assert(io.open('YuE2 REAPER.lua','rb'))
local source=sourceFile:read('*a'); sourceFile:close()
local referenced={}
for key in source:gmatch("T%('([%w_]+)'") do referenced[key]=true end
for key in source:gmatch("local_message%('([%w_]+)'") do referenced[key]=true end
for list in source:gmatch("local%s+[%w_]*LabelKeys%s*=%s*(%b{})") do
  for key in list:gmatch("'([%w_]+)'") do referenced[key]=true end
end
for _,key in ipairs({'add_audio_file','choose_audio_file','import_another_copy','import_here_now'}) do
  referenced[key]=true
end
local referencedCount=0
for key in pairs(referenced) do
  referencedCount=referencedCount+1
  truthy(en[key] and ru[key],'main key missing '..key)
end
truthy(referencedCount>70,'main script translation coverage')
truthy(source:find("GetExtState('YuE2 REAPER MLX', 'language'",1,true),'loads persisted language')
truthy(source:find("SetExtState('YuE2 REAPER MLX', 'language', lang, true)",1,true),'persists language')
truthy(source:find("put(candidate .. '/lang.txt', lang)",1,true),'passes language to worker')
truthy(source:find("sectionTags.draw(I,ctx,lyrics)",1,true),'section tags still wired')
truthy(source:find("changed,lyrics=sectionTags.draw(I,ctx,lyrics)",1,true),'section tags return order preserved')

print('Localization: '..checks..' checks PASS')
