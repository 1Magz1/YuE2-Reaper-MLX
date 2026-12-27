-- Auto-wrap for ReaImGui 0.9.3+ (the style field is a prose prompt, not lyrics).
-- Replaces only existing whitespace; never inserts/removes characters on wrap.
local M={}

-- UTF-8 continuation bytes have zero width; measure non-ASCII leading
-- characters conservatively with a representative wide glyph.
function M.wrap(text,pixels,widths,unicodeWidth)
  text=text:gsub('[\r\n\t]',' ')
  local bytes={}
  for i=1,#text do bytes[i]=text:byte(i) end
  local lineWidth, lastSpace, spaceEnd, lineStart=0,0,0,1
  for i,b in ipairs(bytes) do
    local width=b<128 and (widths[b+1] or unicodeWidth) or (b>=192 and unicodeWidth or 0)
    lineWidth=lineWidth+width
    if b==32 then lastSpace=i; spaceEnd=lineWidth end
    if lineWidth>pixels and lastSpace>=lineStart then
      bytes[lastSpace]=10
      lineWidth=lineWidth-spaceEnd
      lineStart=lastSpace+1
      lastSpace=0
    end
  end
  -- Limit unpack size: user style normally <= 2,000 chars.
  local chunks={}
  for i=1,#bytes,256 do chunks[#chunks+1]=string.char(table.unpack(bytes,i,math.min(i+255,#bytes))) end
  return table.concat(chunks)
end

local eel=[[
  // All replacements are one ASCII whitespace byte: cursor offsets remain valid.
  strcpy(#wrapped,#Buf);
  n=strlen(#wrapped);
  i=0; line_start=0; last_space=-1; line_width=0; space_end=0;
  loop(n,
    b=str_getchar(#wrapped,i);
    b < 0 ? b+=256;
    (b==10 || b==13 || b==9) ? (
      b=32;
      str_setchar(#wrapped,i,b);
    );
    w=b<128 ? glyph[b] : (b>=192 ? unicode_width : 0);
    line_width+=w;
    b==32 ? (last_space=i; space_end=line_width;);
    (line_width>max_pixels && last_space>=line_start) ? (
      str_setchar(#wrapped,last_space,10);
      line_width-=space_end;
      line_start=last_space+1;
      last_space=-1;
    );
    i+=1;
  );
  strcmp(#Buf,#wrapped)!=0 ? (
    old_cursor=CursorPos;
    old_start=SelectionStart;
    old_end=SelectionEnd;
    InputTextCallback_DeleteChars(0,strlen(#Buf));
    InputTextCallback_InsertChars(0,#wrapped);
    CursorPos=min(old_cursor,strlen(#wrapped));
    SelectionStart=min(old_start,strlen(#wrapped));
    SelectionEnd=min(old_end,strlen(#wrapped));
  );
]]

function M.new(I,r,ctx)
  local state={active=false,widths=nil,last_width=nil,last_text=nil,callback=nil,configured=nil}

  -- The EEL Function object is a ReaImGui resource: it is garbage-collected
  -- after a few frames without use. Release it while this field is not being
  -- drawn and recreate it on return; using a stale pointer aborts the script
  -- with ReaScriptError (which pcall cannot catch).
  local function newCallback()
    local ok,callback=pcall(function() return I.CreateFunctionFromEEL(eel) end)
    if ok then return callback end
    return nil
  end

  local function configure(self)
    I.Function_SetValue(self.callback,'glyph',0)
    self.glyphArray=r.new_array(self.widths)
    I.Function_SetValue_Array(self.callback,'glyph',self.glyphArray)
    I.Function_SetValue(self.callback,'unicode_width',self.unicodeWidth)
    self.configured=self.callback
  end

  function state:release()
    self.callback=nil
    self.configured=nil
  end

  function state:draw(text,height,id)
    height=height or 145
    id=id or '##style'
    local available=I.GetContentRegionAvail(ctx)
    -- Account for field frame padding and vertical scrollbar.
    local pixels=math.max(20,available-28)
    local fontHeight=I.GetTextLineHeight(ctx)
    local remeasured=false
    if not self.widths or self.fontHeight~=fontHeight then
      self.widths={}
      self.fontHeight=fontHeight
      for b=0,127 do
        local c=(b>=32 and b<=126) and string.char(b) or ' '
        local width=I.CalcTextSize(ctx,c)
        self.widths[b+1]=width
      end
      self.unicodeWidth=math.max(I.CalcTextSize(ctx,'W'),fontHeight)
      remeasured=true
      self.last_width=nil
    end
    if not self.callback then
      self.callback=newCallback()
      self.configured=nil
    end
    if self.callback and (remeasured or self.configured~=self.callback) then
      configure(self)
    end
    -- Pre-wrap presets and reflow after resize or blur; do not overwrite
    -- ImGui's owned active editing buffer from Lua.
    if not self.active and (self.last_text~=text or self.last_width~=pixels) then
      text=M.wrap(text,pixels,self.widths,self.unicodeWidth)
    end
    local changed,edited
    if self.callback then
      I.Function_SetValue(self.callback,'max_pixels',pixels)
      changed,edited=I.InputTextMultiline(ctx,id,text,-1,height,I.InputTextFlags_CallbackAlways,self.callback)
    else
      changed,edited=I.InputTextMultiline(ctx,id,text,-1,height)
    end
    self.active=I.IsItemActive(ctx)
    if not self.active then edited=M.wrap(edited,pixels,self.widths,self.unicodeWidth) end
    self.last_width=pixels
    self.last_text=edited
    -- Fallback for older builds when the EEL callback cannot be compiled.
    if not self.callback and self.active then
      I.TextWrapped(ctx,edited:gsub('[\r\n\t]',' '))
    end
    return changed,edited
  end
  return state
end
return M
