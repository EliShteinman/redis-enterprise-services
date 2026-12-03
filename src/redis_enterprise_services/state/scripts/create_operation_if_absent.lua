local operation_key = KEYS[1]
local open_set_key = KEYS[2]
local heartbeat_key = KEYS[3]
local operation_json = ARGV[1]
local trace_id = ARGV[2]
local open_set_command = ARGV[3]
local heartbeat_value = ARGV[4]
local heartbeat_expiry = ARGV[5]

local existing = redis.call('GET', operation_key)
if existing then
    return existing
end
redis.call('SET', operation_key, operation_json)
redis.call(open_set_command, open_set_key, trace_id)
set_with_expiry(heartbeat_key, heartbeat_value, heartbeat_expiry)
return false
