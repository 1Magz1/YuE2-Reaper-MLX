-- Section tag buttons under the Style prompt; append tags to Lyrics one per line.
local M={}

M.tags={'[Intro]','[Verse]','[Pre-Chorus]','[Chorus]','[Bridge]','[Interlude]','[Solo]','[Outro]'}

function M.append(text,tag)
  if text=='' then return tag end
  if text:sub(-1)=='\n' then return text..tag end
  return text..'\n'..tag
end

function M.draw(I,ctx,text)
  local clicked=nil
  I.PushStyleVar(ctx,I.StyleVar_FrameRounding,9)
  local available=rawget(I,'GetContentRegionAvail') and I.GetContentRegionAvail(ctx) or math.huge
  local used=0
  for i,tag in ipairs(M.tags) do
    local measured=rawget(I,'CalcTextSize') and I.CalcTextSize(ctx,tag) or #tag*8
    local width=measured+20 -- frame padding, matching the main theme
    if i>1 and used+8+width<=available then
      I.SameLine(ctx); used=used+8+width
    else
      used=width
    end
    if I.Button(ctx,tag) then clicked=tag end
  end
  I.PopStyleVar(ctx,1)
  if not clicked then return false,text end
  return true,M.append(text,clicked)
end

return M
