-- Section tags append to Lyrics top-to-bottom and render rounded buttons.
local tags=dofile('section_tags.lua')
local checks=0
local function same(a,b,msg) checks=checks+1; assert(a==b,(msg or '')..': '..tostring(a)..' != '..tostring(b)) end

local expected={'[Intro]','[Verse]','[Pre-Chorus]','[Chorus]','[Bridge]','[Interlude]','[Solo]','[Outro]'}
same(#tags.tags,#expected,'tag count')
for i,tag in ipairs(expected) do same(tags.tags[i],tag,'tag '..i) end

same(tags.append('', '[Intro]'),'[Intro]','append empty')
same(tags.append('[Intro]','[Verse]'),'[Intro]\n[Verse]','append line')
same(tags.append('[Verse]\n','[Chorus]'),'[Verse]\n[Chorus]','append after newline')
same(tags.append('[Verse]\n\n','[Bridge]'),'[Verse]\n\n[Bridge]','append after blank line')

local labels,pushed,popped,sameLines={},0,0,0
local I={
  StyleVar_FrameRounding='StyleVar_FrameRounding',
  PushStyleVar=function(ctx,idx,val)
    same(idx,'StyleVar_FrameRounding','style var');same(val,9,'rounding');pushed=pushed+1
  end,
  PopStyleVar=function(ctx,count) same(count,1,'pop count');popped=popped+1 end,
  SameLine=function(ctx) sameLines=sameLines+1 end,
  Button=function(ctx,label)
    labels[#labels+1]=label
    return label=='[Bridge]'
  end,
}
local changed,text=tags.draw(I,{},'[Intro]\n[Verse]')
same(changed,true,'clicked')
same(text,'[Intro]\n[Verse]\n[Bridge]','appended below')
same(pushed,1,'pushed');same(popped,1,'popped');same(sameLines,#expected-1,'same lines')
for i,tag in ipairs(expected) do same(labels[i],tag,'button '..i) end

local clicked,unchanged=tags.draw({
  StyleVar_FrameRounding='StyleVar_FrameRounding',
  PushStyleVar=function() end,PopStyleVar=function() end,SameLine=function() end,
  Button=function() return false end,
},{},'keep')
same(clicked,false,'no click flag');same(unchanged,'keep','no click text')
same(type(text),'string','text stays string')
local narrowButtons,narrowSameLines=0,0
tags.draw({
  StyleVar_FrameRounding='StyleVar_FrameRounding',
  PushStyleVar=function() end,PopStyleVar=function() end,
  GetContentRegionAvail=function() return 125 end,
  CalcTextSize=function(_,label) return #label*8 end,
  SameLine=function() narrowSameLines=narrowSameLines+1 end,
  Button=function() narrowButtons=narrowButtons+1; return false end,
},{},'')
same(narrowButtons,#expected,'all tags rendered in a narrow column')
same(narrowSameLines,0,'tags wrap in a narrow column')
local soloClicked,soloText=tags.draw({
  StyleVar_FrameRounding='StyleVar_FrameRounding',
  PushStyleVar=function() end,PopStyleVar=function() end,SameLine=function() end,
  Button=function(_,label) return label=='[Solo]' end,
},{},'[Interlude]')
same(soloClicked,true,'Solo clicked')
same(soloText,'[Interlude]\n[Solo]','Solo appended on a new line')
print('Section tags: '..checks..' checks PASS')
