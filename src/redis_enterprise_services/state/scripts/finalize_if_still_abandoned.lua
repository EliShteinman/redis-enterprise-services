local operation_key = KEYS[1]
local open_set_key = KEYS[2]
local heartbeat_key = KEYS[3]
local saga_record_key = KEYS[4]
local held_locks_key = KEYS[5]
local lock_keys = {unpack(KEYS, 6)}
local operation_json = ARGV[1]
local trace_id = ARGV[2]
local operation_expiry = ARGV[3]
local open_set_command = ARGV[4]
local interrupted_saga_json = ARGV[5]
local expected_saga_json = ARGV[6]
local no_saga_json = ARGV[7]
local operation_status_field = ARGV[8]
local running_status = ARGV[9]
local not_abandoned_result = ARGV[10]
local saga_changed_result = ARGV[11]
local finalized_result = ARGV[12]
local no_operation_record_result = ARGV[13]

if redis.call('EXISTS', heartbeat_key) == 1 then
    return not_abandoned_result
end
local stored_operation = redis.call('GET', operation_key)
if not stored_operation then
    redis.call('SREM', open_set_key, trace_id)
    return no_operation_record_result
end
if cjson.decode(stored_operation)[operation_status_field] ~= running_status then
    return not_abandoned_result
end
local stored_saga = redis.call('GET', saga_record_key)
if (stored_saga or no_saga_json) ~= expected_saga_json then
    return saga_changed_result
end
set_with_expiry(operation_key, operation_json, operation_expiry)
redis.call(open_set_command, open_set_key, trace_id)
if interrupted_saga_json ~= no_saga_json then
    redis.call('SET', saga_record_key, interrupted_saga_json)
end
release_owned_locks(held_locks_key, lock_keys, trace_id)
return finalized_result
