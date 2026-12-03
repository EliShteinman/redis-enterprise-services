local heartbeat_keys = KEYS
local heartbeat_value = ARGV[1]
local heartbeat_expiry = cjson.decode(ARGV[2])

for _, heartbeat_key in ipairs(heartbeat_keys) do
    redis.call('SET', heartbeat_key, heartbeat_value, unpack(heartbeat_expiry))
end
return true
