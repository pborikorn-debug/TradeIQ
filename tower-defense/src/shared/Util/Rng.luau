--!strict
-- Small deterministic PRNG (mulberry32-style) so logic can run identically in tests and in game.
local Rng = {}
Rng.__index = Rng

export type Rng = typeof(setmetatable({} :: { state: number }, Rng))

function Rng.new(seed: number?): Rng
	local s = math.floor(seed or (os.clock() * 1e6 + os.time())) % 4294967296
	if s == 0 then
		s = 0x9E3779B9
	end
	return setmetatable({ state = s }, Rng)
end

-- Uniform float in [0, 1)
function Rng.next(self: Rng): number
	local s = (self.state + 0x6D2B79F5) % 4294967296
	self.state = s
	local t = bit32.bxor(s, bit32.rshift(s, 15))
	t = bit32.band(t * 1 % 4294967296, 0xFFFFFFFF)
	-- 32-bit multiply without overflow: split into 16-bit halves
	local function mul(a: number, b: number): number
		local al, ah = bit32.band(a, 0xFFFF), bit32.rshift(a, 16)
		local bl, bh = bit32.band(b, 0xFFFF), bit32.rshift(b, 16)
		return ((ah * bl + al * bh) % 65536 * 65536 + al * bl) % 4294967296
	end
	t = mul(bit32.bxor(s, bit32.rshift(s, 15)), bit32.bor(s, 1))
	t = bit32.bxor(t, (t + mul(bit32.bxor(t, bit32.rshift(t, 7)), bit32.bor(t, 61))) % 4294967296)
	local r = bit32.bxor(t, bit32.rshift(t, 14))
	return r / 4294967296
end

-- Integer in [lo, hi]
function Rng.int(self: Rng, lo: number, hi: number): number
	return lo + math.floor(self:next() * (hi - lo + 1))
end

function Rng.range(self: Rng, lo: number, hi: number): number
	return lo + self:next() * (hi - lo)
end

function Rng.chance(self: Rng, p: number): boolean
	return self:next() < p
end

function Rng.pick<T>(self: Rng, list: { T }): T
	return list[self:int(1, #list)]
end

-- Picks an entry from { {weight = n, ...}, ... }
function Rng.weighted<T>(self: Rng, list: { T }, weightKey: string?): T
	local key = weightKey or "weight"
	local total = 0
	for _, item in list do
		total += (item :: any)[key]
	end
	local roll = self:next() * total
	for _, item in list do
		roll -= (item :: any)[key]
		if roll < 0 then
			return item
		end
	end
	return list[#list]
end

function Rng.shuffle<T>(self: Rng, list: { T }): { T }
	for i = #list, 2, -1 do
		local j = self:int(1, i)
		list[i], list[j] = list[j], list[i]
	end
	return list
end

return Rng
