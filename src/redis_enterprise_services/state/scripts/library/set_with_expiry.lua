local function set_with_expiry(key, value, expiry_options_json)
    redis.call('SET', key, value, unpack(cjson.decode(expiry_options_json)))
end
