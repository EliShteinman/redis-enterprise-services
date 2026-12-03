local held_locks_key = KEYS[1]
local lock_keys = {unpack(KEYS, 2)}
local owner = ARGV[1]

return release_owned_locks(held_locks_key, lock_keys, owner)
