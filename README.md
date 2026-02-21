# Claude Code Statistics - Home Assistant Integration

A custom Home Assistant integration that displays Anthropic API usage statistics from the Claude Admin API.

## Features

This integration creates the following sensors tracking your organization's Claude API usage:

- **Input Tokens**: Total input tokens used across all API calls
- **Output Tokens**: Total output tokens generated
- **Cache Read Tokens**: Total tokens read from prompt caching
- **Cache Creation Tokens**: Total tokens used to create cache entries
- **Total Cost**: Total API cost in USD
- **Requests Today**: Number of API requests made today

All sensors update every 5 minutes with data from the Anthropic Admin API.

## Requirements

- Home Assistant 2023.1 or later
- Anthropic organization with Admin role access
- Admin API key from the Anthropic console

## Installation

### HACS (Recommended)

1. Add this repository as a custom repository in HACS
2. Search for "Claude Code Statistics" in HACS
3. Click Install
4. Restart Home Assistant

### Manual Installation

1. Copy the `custom_components/claude_code` directory to your Home Assistant `custom_components` directory:

```bash
cp -r custom_components/claude_code /path/to/homeassistant/config/custom_components/
```

2. Restart Home Assistant

## Configuration

1. Go to **Settings** → **Devices & Services**
2. Click **Add Integration**
3. Search for "Claude Code Statistics"
4. Enter your credentials:
   - **Admin API Key**: Your Anthropic Admin API key (starts with `sk-ant-admin-...`)
   - **Organization ID**: Your organization ID from the Anthropic console

### Getting Your Credentials

**Admin API Key:**
1. Go to [Claude Console](https://console.anthropic.com/)
2. Navigate to API Keys section
3. Create a new Admin API Key (requires Admin role)
4. Admin API keys start with `sk-ant-admin-...`

**Organization ID:**
1. In the Claude Console, go to Settings
2. Find your Organization ID in the organization settings

**Note**: Only organization members with the Admin role can create and use Admin API keys.

## Sensors

All sensors are created automatically when you add the integration:

| Sensor | Entity ID | Description |
|--------|-----------|-------------|
| Input Tokens | `sensor.claude_code_input_tokens` | Total input tokens |
| Output Tokens | `sensor.claude_code_output_tokens` | Total output tokens |
| Cache Read Tokens | `sensor.claude_code_cache_read_tokens` | Cached input tokens read |
| Cache Creation Tokens | `sensor.claude_code_cache_creation_tokens` | Tokens used for caching |
| Total Cost | `sensor.claude_code_total_cost` | Total cost in USD |
| Requests Today | `sensor.claude_code_requests_today` | API requests made today |

### Sensor Attributes

**All Sensors:**
- `models`: Breakdown of usage by Claude model
- `last_updated`: Timestamp of last API update

**Models Attribute Example:**
```yaml
models:
  claude-opus-4-5:
    input_tokens: 1234
    output_tokens: 5678
    requests: 42
  claude-sonnet-4-5:
    input_tokens: 9876
    output_tokens: 5432
    requests: 38
```

## Example Dashboard

Add this to your Lovelace dashboard:

```yaml
type: entities
title: Claude API Usage
entities:
  - entity: sensor.claude_code_input_tokens
  - entity: sensor.claude_code_output_tokens
  - entity: sensor.claude_code_cache_read_tokens
  - entity: sensor.claude_code_total_cost
  - entity: sensor.claude_code_requests_today
```

Or use a statistics card:

```yaml
type: horizontal-stack
cards:
  - type: statistic
    entity: sensor.claude_code_total_cost
    name: Total Cost
    period:
      calendar:
        period: month
  - type: statistic
    entity: sensor.claude_code_requests_today
    name: Requests Today
```

## Example Automations

### Cost Threshold Alert

Get notified when your total cost exceeds a threshold:

```yaml
automation:
  - alias: "Claude API: Cost Alert"
    trigger:
      - platform: numeric_state
        entity_id: sensor.claude_code_total_cost
        above: 10  # Adjust threshold
    action:
      - service: notify.notify
        data:
          title: "Claude API Cost Alert"
          message: "Total API cost has reached ${{ states('sensor.claude_code_total_cost') }}"
```

### Daily Usage Report

Send a daily summary:

```yaml
automation:
  - alias: "Claude API: Daily Report"
    trigger:
      - platform: time
        at: "23:00:00"
    condition:
      - condition: numeric_state
        entity_id: sensor.claude_code_requests_today
        above: 0
    action:
      - service: notify.notify
        data:
          title: "Claude API Daily Report"
          message: >
            Today's Usage:
            - Requests: {{ states('sensor.claude_code_requests_today') }}
            - Cost: ${{ states('sensor.claude_code_total_cost') }}
```

## API Usage

This integration polls the Anthropic Admin API every 5 minutes using these endpoints:

- `/v1/organizations/{org_id}/usage_report/messages`
- `/v1/organizations/{org_id}/cost_report`

Each poll makes 2 API requests. At the default 5-minute interval:
- Requests per day: 576 (288 × 2)
- Requests per month: ~17,280

Admin API usage endpoint calls are typically free or very low cost. Check Anthropic's pricing for current rates.

## Data Privacy

- Your Admin API key is stored securely in Home Assistant's configuration
- API calls are made directly to Anthropic's servers (`api.anthropic.com`)
- No data is sent to any third parties
- All communication uses HTTPS encryption

## Troubleshooting

### Sensors show "Unavailable"

- Check that your Admin API key is valid
- Verify you have Admin role access in your organization
- Check Home Assistant logs for API errors: Settings → System → Logs

### "Invalid API key" error

- Ensure your API key starts with `sk-ant-admin-...` (not `sk-ant-api-...`)
- Only Admin API keys work with this integration
- Regular API keys will not work

### "Already configured" error

- The integration prevents duplicate entries for the same organization
- Remove the existing entry first if you need to reconfigure

### API rate limit errors

- Default polling interval is 5 minutes
- You can adjust the interval in `const.py` if needed
- Check Anthropic's rate limits for Admin API

## Advanced Configuration

### Changing Update Interval

To change how often sensors update, edit `custom_components/claude_code/const.py`:

```python
DEFAULT_SCAN_INTERVAL = timedelta(minutes=5)  # Change to your preference
```

Recommended range: 1-15 minutes. Lower values increase API calls.

## Support

For issues or questions:
- Check the [GitHub Issues](https://github.com/anthropics/claude-code/issues)
- Review Home Assistant logs for detailed error messages

## License

This integration is provided as-is for personal and organizational use with the Anthropic API.

## Credits

Built for use with the [Anthropic Claude API](https://www.anthropic.com/api).
