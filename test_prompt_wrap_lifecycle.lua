-- Mock lifecycle test for prompt_wrap: ReaImGui Function resources are
-- garbage-collected after a few frames without use. Using a dead callback
-- aborts the script (ReaScriptError), so the field must drop and recreate it.
local wrap=dofile('prompt_wrap.lua')

local live={}          -- all Function resources
local nextId=0
local function newFunc()
  nextId=nextId+1
  local f={id=nextId,keepAlive=2,dead=false}
  live[#live+1]=f
  return f
end
local function tick()
  for _,f in ipairs(live) do
    if not f.dead then
      if f.keepAlive<0 then f.dead=true
      else f.keepAlive=f.keepAlive-1 end
    end
  end
end
local function validFunc(f, who)
  if type(f)~='table' or f.dead or f.keepAlive<0 then
    error('invalid ImGui_Function* in '..who..' (dead resource used)',0)
  end
  f.keepAlive=2
end

local I={
  GetContentRegionAvail=function() return 400 end,
  GetTextLineHeight=function() return 16 end,
  CalcTextSize=function(ctx,c) return #c*8 end,
  CreateFunctionFromEEL=function(code) return newFunc() end,
  Function_SetValue=function(f,name,v) validFunc(f,'Function_SetValue/'..tostring(name)) end,
  Function_SetValue_Array=function(f,name,a) validFunc(f,'Function_SetValue_Array/'..tostring(name)) end,
  InputTextMultiline=function(ctx,label,text,a,b,flags,cb)
    if cb~=nil then validFunc(cb,'InputTextMultiline') end
    return false,text
  end,
  IsItemActive=function() return false end,
  InputTextFlags_CallbackAlways=1024,
  TextWrapped=function() end,
}
local r={new_array=function(t) return {data=t} end}
local ctx={}

local field=wrap.new(I,r,ctx)
assert(field.callback==nil,'callback should be created lazily')

-- Create workflow: draw every frame, timer ticks between frames.
field:draw('dark synthwave style')
assert(field.callback and not field.callback.dead,'callback alive after first draw')
local firstCallback=field.callback
for i=1,20 do
  tick()
  field:draw('dark synthwave style')
end
assert(field.callback==firstCallback and not firstCallback.dead,'same callback kept alive across frames')

-- Leave Create workflow: release, then several idle timer ticks.
field:release()
assert(field.callback==nil,'release drops callback reference')
for i=1,5 do tick() end
assert(firstCallback.dead,'released callback eventually collected')

-- Return to Create workflow: must recreate, not use the dead pointer.
local ok,err=pcall(function() field:draw('dark synthwave style') end)
assert(ok,'draw after release must not use stale callback: '..tostring(err))
assert(field.callback and field.callback~=firstCallback,'new callback created after release')
assert(not field.callback.dead,'new callback is alive')
for i=1,20 do tick(); field:draw('dark synthwave style') end
assert(not field.callback.dead,'new callback kept alive')

-- Sanity: the mock really rejects dead callbacks.
local rejected=pcall(function() I.Function_SetValue(firstCallback,'x',1) end)
assert(not rejected,'mock detects dead callback use')

print('Prompt wrap lifecycle: PASS')
