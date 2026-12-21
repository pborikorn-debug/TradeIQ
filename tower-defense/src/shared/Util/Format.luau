--!strict
local Format = {}

local SUFFIX = { "", "K", "M", "B", "T", "Qa", "Qi" }

-- 1234 -> "1,234"
function Format.commas(n: number): string
	local s = tostring(math.floor(n + 0.5))
	local out, count = "", 0
	for i = #s, 1, -1 do
		local ch = string.sub(s, i, i)
		if count == 3 and ch ~= "-" then
			out = "," .. out
			count = 0
		end
		out = ch .. out
		count += 1
	end
	return out
end

-- 1234567 -> "1.23M"
function Format.short(n: number): string
	if n < 10000 then
		return Format.commas(n)
	end
	local i = 1
	while n >= 1000 and i < #SUFFIX do
		n /= 1000
		i += 1
	end
	if n >= 100 then
		return string.format("%.0f%s", n, SUFFIX[i])
	elseif n >= 10 then
		return string.format("%.1f%s", n, SUFFIX[i])
	end
	return string.format("%.2f%s", n, SUFFIX[i])
end

function Format.percent(p: number, decimals: number?): string
	local d = decimals or 0
	local s = string.format("%." .. d .. "f", p * 100)
	if d > 0 then
		s = string.gsub(string.gsub(s, "0+$", ""), "%.$", "")
	end
	return s .. "%"
end

function Format.signedPercent(p: number): string
	local sign = if p >= 0 then "+" else "-"
	local v = math.abs(p) * 100
	local s = if math.abs(v - math.floor(v + 0.5)) < 0.01 then string.format("%d", math.floor(v + 0.5)) else string.format("%.1f", v)
	return sign .. s .. "%"
end

function Format.time(seconds: number): string
	local s = math.max(0, math.floor(seconds))
	if s >= 3600 then
		return string.format("%d:%02d:%02d", s // 3600, (s % 3600) // 60, s % 60)
	end
	return string.format("%d:%02d", s // 60, s % 60)
end

function Format.duration(seconds: number): string
	local s = math.max(0, math.floor(seconds))
	if s >= 86400 then
		return string.format("%dd %dh", s // 86400, (s % 86400) // 3600)
	elseif s >= 3600 then
		return string.format("%dh %dm", s // 3600, (s % 3600) // 60)
	elseif s >= 60 then
		return string.format("%dm %ds", s // 60, s % 60)
	end
	return string.format("%ds", s)
end

return Format
