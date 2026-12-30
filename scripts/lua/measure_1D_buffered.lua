-- QArray 1D / ray sweep: configures each setter's scan range on axis 0,
-- then executes DIFFERENTIAL_SCAN to acquire the 1D charge sensor trace.
local function Measure1DBuffered(ctx, setVoltageDomains, getters, numSteps, setters)
	assert(#setVoltageDomains == #setters, "one domain is required per setter")
	for i, setter in ipairs(setters) do
		local domain = setVoltageDomains[i]
		local cfg = instrument_call_stack.new({
			instrument = setter:get_instrument_name(),
			group = setter:get_channel_group(),
			channel = setter:get_channel(),
			command = "CONFIGURE_SCAN",
		})
		ctx:call(cfg, domain:get_min(), domain:get_max(), numSteps, 0)
	end

	for _, getter in ipairs(getters) do
		local scan = instrument_call_stack.new({
			instrument = getter:get_instrument_name(),
			group = getter:get_channel_group(),
			channel = getter:get_channel(),
			command = "DIFFERENTIAL_SCAN",
		})
		ctx:call(scan)
	end
end

return { main = Measure1DBuffered }
