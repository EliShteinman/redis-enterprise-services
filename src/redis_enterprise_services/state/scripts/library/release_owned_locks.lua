local function release_owned_locks(held_locks_key, lock_keys, owner)
    local released = 0
    for _, lock_key in ipairs(lock_keys) do
        if redis.call('GET', lock_key) == owner then
            released = released + redis.call('DEL', lock_key)
        end
        redis.call('SREM', held_locks_key, lock_key)
    end
    return released
end
