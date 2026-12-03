local held_locks_key = KEYS[1]
local lock_keys = {unpack(KEYS, 2)}
local owner = ARGV[1]

for _, lock_key in ipairs(lock_keys) do
    local holder = redis.call('GET', lock_key)
    if holder then
        return holder
    end
end
for _, lock_key in ipairs(lock_keys) do
    redis.call('SET', lock_key, owner)
    redis.call('SADD', held_locks_key, lock_key)
end
return false
