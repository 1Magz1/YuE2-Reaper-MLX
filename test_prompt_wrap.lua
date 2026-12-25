local wrap=dofile('prompt_wrap.lua')
local widths={}
for i=1,128 do widths[i]=1 end
local function same(a,b) assert(a==b,a..' != '..b) end
same(wrap.wrap('alpha beta gamma',10,widths,1),'alpha beta\ngamma')
same(wrap.wrap('alpha beta\ngamma',20,widths,1),'alpha beta gamma')
same(wrap.wrap('alpha beta gamma',6,widths,1),'alpha\nbeta\ngamma')
same(wrap.wrap('superlongtoken x',3,widths,1),'superlongtoken\nx')
same(wrap.wrap('',5,widths,1),'')
local rus='мрачный синтезатор и бас'
local wrapped=wrap.wrap(rus,9,widths,1)
same(wrapped:gsub('\n',' '),rus)
assert(utf8.len(wrapped))
-- Test that editing/pasting does not lose whitespace bytes or punctuation.
local text='warm pads, dark synths; gated drums.'
local result=wrap.wrap(text,11,widths,1)
same(result:gsub('\n',' '),text)
assert(#text==#result)
print('Prompt wrap: 8 checks PASS')
