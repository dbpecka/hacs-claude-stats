# Changelog

## Version 2.0 - API-Only Simplification

### Major Changes

**Removed local file mode** - Integration now exclusively uses the Anthropic Admin API.

### Why This Change?

- **Simpler**: Single code path, easier to maintain
- **More reliable**: Official API endpoints with consistent data
- **Better scope**: Organization-wide usage instead of just CLI
- **Cleaner code**: Removed all file I/O complexity

### Breaking Changes

- **Local file monitoring removed**: If you were using `~/.claude/stats-cache.json`, this is no longer supported
- **Admin API key required**: You must have an Anthropic Admin API key to use this integration
- **Different sensors**: Previous local-mode sensors (sessions, tool calls, longest session) are no longer available

### What's New

**Simplified Configuration:**
- Single-step setup
- Just enter Admin API key and Organization ID
- Automatic duplicate prevention

**Bug Fixes:**
- Fixed timezone-naive datetime usage
- Added None checks for coordinator data
- Improved API error messages with response bodies
- Added proper monetary device class for cost sensor
- Added suggested display precision for cost values
- Fixed unique_id to prevent duplicates

**Code Improvements:**
- Using `dt_util.now()` for timezone-aware datetime
- Better error handling with detailed API responses
- Removed blocking I/O operations
- Changed iot_class to "cloud_polling"
- Cleaner sensor naming (removed "API" prefix from display names)

### Sensors

All sensors track organization-wide Anthropic API usage:

| Sensor | Entity ID | Description |
|--------|-----------|-------------|
| Input Tokens | `sensor.claude_code_input_tokens` | Total input tokens |
| Output Tokens | `sensor.claude_code_output_tokens` | Total output tokens |
| Cache Read Tokens | `sensor.claude_code_cache_read_tokens` | Cached tokens read |
| Cache Creation Tokens | `sensor.claude_code_cache_creation_tokens` | Tokens used for caching |
| Total Cost | `sensor.claude_code_total_cost` | Total cost in USD |
| Requests Today | `sensor.claude_code_requests_today` | API requests today |

### Migration Guide

If you were using the local file version:

1. **Remove the old integration** from Home Assistant
2. **Get your Admin API credentials:**
   - Go to [console.anthropic.com](https://console.anthropic.com/)
   - Create an Admin API key (requires Admin role)
   - Note your Organization ID
3. **Add the new integration:**
   - Settings → Devices & Services → Add Integration
   - Search "Claude Code Statistics"
   - Enter your Admin API key and Organization ID
4. **Update dashboards:**
   - Entity IDs have changed (see table above)
   - Update any references to removed sensors (sessions, tool calls, etc.)
5. **Update automations:**
   - Review automation triggers using the old entity IDs
   - Adjust thresholds for new API-based metrics

### Files Changed

**Modified:**
- `config_flow.py` - Simplified to single-step API configuration
- `sensor.py` - Now using API implementation exclusively
- `strings.json` - Updated for API-only mode
- `manifest.json` - Changed iot_class to cloud_polling
- `README.md` - Complete rewrite for API-only usage
- `example-dashboard.yaml` - Updated entity IDs
- `example-automations.yaml` - New API-focused automations

**Removed:**
- `sensor_api.py` - Merged into sensor.py
- Local file mode code
- Outdated documentation files

### Technical Details

**API Endpoints Used:**
- `/v1/organizations/{org_id}/usage_report/messages`
- `/v1/organizations/{org_id}/cost_report`

**Update Frequency:**
- Default: Every 5 minutes
- Configurable in `const.py`

**API Calls:**
- 2 requests per update cycle
- 576 requests per day (at 5-minute interval)
- ~17,280 requests per month

### Known Limitations

- Requires Admin role in Anthropic organization
- Organization-level data only (cannot distinguish individual users)
- Subject to Anthropic API rate limits
- Small API cost for usage endpoint calls (typically negligible)

### Future Enhancements

Potential future additions:
- Options flow for reconfiguration
- Configurable update interval via UI
- Historical data tracking
- Per-workspace breakdown (if API supports)
- Cost prediction based on usage trends
