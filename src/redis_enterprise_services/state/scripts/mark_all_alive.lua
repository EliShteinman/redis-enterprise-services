local heartbeat_keys = KEYS
local heartbeat_value = ARGV[1]
local heartbeat_expiry = ARGV[2]

for _, heartbeat_key in ipairs(heartbeat_keys) do
    set_with_expiry(heartbeat_key, heartbeat_value, heartbeat_expiry)
end
return true
