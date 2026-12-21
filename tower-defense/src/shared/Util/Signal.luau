--!strict
-- Minimal signal for local (same-machine) events.
local Signal = {}
Signal.__index = Signal

export type Connection = { Disconnect: (self: Connection) -> (), connected: boolean }

function Signal.new()
	return setmetatable({ handlers = {} :: { any } }, Signal)
end

function Signal:Connect(fn: (...any) -> ()): Connection
	local handlers = self.handlers
	local entry = { fn = fn }
	table.insert(handlers, entry)
	local conn = { connected = true } :: any
	function conn.Disconnect(c)
		if not c.connected then
			return
		end
		c.connected = false
		local i = table.find(handlers, entry)
		if i then
			table.remove(handlers, i)
		end
	end
	return conn
end

function Signal:Fire(...: any)
	for _, entry in table.clone(self.handlers) do
		task.spawn(entry.fn, ...)
	end
end

return Signal
