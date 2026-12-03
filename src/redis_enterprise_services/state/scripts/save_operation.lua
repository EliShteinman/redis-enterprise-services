local operation_key = KEYS[1]
local open_set_key = KEYS[2]
local operation_json = ARGV[1]
local trace_id = ARGV[2]
local operation_expiry = ARGV[3]
local open_set_command = ARGV[4]

set_with_expiry(operation_key, operation_json, operation_expiry)
redis.call(open_set_command, open_set_key, trace_id)
return true
