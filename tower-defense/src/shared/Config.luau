--!strict
-- Global tuning constants. The game title is a working title: change TITLE here and
-- every screen picks it up.
local Config = {
	TITLE = "Aurora Bastion",
	SUBTITLE = "Update 1 - Winterfall Event",
	VERSION = "0.1.0",

	-- Units
	MAX_UNIT_LEVEL = 100,
	LEVEL_BONUS_PER_LEVEL = 0.0025, -- +0.25% damage and range per level
	MAX_UPGRADE = 6,
	TEAM_SIZE = 6,
	MAX_TOWERS_PER_PLAYER = 28,
	SELL_REFUND = 0.6,
	INVENTORY_CAP = 400,

	-- Summoning
	SUMMON_COST = 50, -- gems
	WINTER_SUMMON_COST = 100, -- snowflakes
	SECRET_MIN_LEVEL = 20,
	LEGENDARY_PITY = 50,
	MYTHIC_PITY = 400,
	WINTER_MYTHIC_PITY = 400,
	AURORA_SECRET_PITY = 150,

	-- Shiny and passes. Gamepass ids are 0 until real ones are created; 0 means "not owned".
	SHINY_BASE_CHANCE = 0.01,
	SHINY_PASS_MULT = 3,
	SHINY_STAT_BONUS = 0.10,
	VIP_SUMMON_DISCOUNT = 0.20,
	GAMEPASS = { ShinyHunter = 0, VIP = 0 },

	-- Winter event
	SKIN_CURRENCY_CAP = 1.0, -- +100%
	SIEGE_SNOWFLAKES_MIN = 4800,
	SIEGE_SNOWFLAKES_MAX = 5200,
	CHALLENGE_ROTATION_SECONDS = 1800,

	-- Match
	START_CASH = 650,
	BASE_HP = 100,
	SIM_HZ = 15,
	SNAPSHOT_HZ = 10,
	WAVE_INTERMISSION = 6,
	ARENA_SPACING = 1400,
	ARENA_Y = 300,
	MAX_PARTY = 4,

	-- New player grant
	STARTER = { gems = 500, coins = 2500, units = { "pip", "bram", "nilo" } },

	DATASTORE = "AuroraBastion_v1",
}

return Config
