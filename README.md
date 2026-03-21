# Claude API Statistics - Home Assistant Integration

A Home Assistant integration that displays Anthropic Claude API usage and cost statistics from the Anthropic Admin API.

## Features

Six sensors track your daily Claude API usage, resetting automatically at midnight. Home Assistant's built-in recorder accumulates the history, so 7-day and monthly views are available natively in the History and Energy dashboards.

- **Input Tokens Today**: Uncached input tokens used today
- **Output Tokens Today**: Output tokens generated today
- **Cache Read Tokens Today**: Tokens read from prompt cache today
- **Cache Creation Tokens Today**: Tokens used to create cache entries today
- **Cost Today**: API spend today in USD
- **Requests Today**: Number of API requests made today

All sensors update every **10 minutes**. Please note that only API usage is included; Anthropic does not publish an API to pull stats from Pro/Max subscription-based usage.

## Requirements

- Home Assistant 2023.1 or later
- Anthropic organization with Admin role access
- Admin API key from the Anthropic console

## Installation

### HACS (Recommended)

1. Search for "Claude Statistics" in HACS
2. Click Install
3. Restart Home Assistant

### Manual Installation

1. Copy the `custom_components/claude_stats` directory to your Home Assistant `custom_components` directory:

```bash
cp -r custom_components/claude_stats /path/to/homeassistant/config/custom_components/
```

2. Restart Home Assistant

## Configuration

1. Go to **Settings** → **Devices & Services**
2. Click **Add Integration**
3. Search for "Claude Statistics"
4. Enter your **Admin API Key**

### Getting Your Admin API Key

1. Go to [Claude Console](https://console.anthropic.com/)
2. Navigate to API Keys section
3. Create a new Admin API Key (requires Admin role)

**Note**: Only organization members with the Admin role can create and use Admin API keys.

## Sensors

All sensors are created automatically when you add the integration. Each sensor resets to 0 at midnight and uses `SensorStateClass.TOTAL` with a `last_reset` timestamp, which allows Home Assistant to correctly track daily statistics.

| Sensor | Entity ID | Description |
|--------|-----------|-------------|
| Input Tokens Today | `sensor.claude_api_statistics_input_tokens_today` | Uncached input tokens today |
| Output Tokens Today | `sensor.claude_api_statistics_output_tokens_today` | Output tokens today |
| Cache Read Tokens Today | `sensor.claude_api_statistics_cache_read_tokens_today` | Cache read tokens today |
| Cache Creation Tokens Today | `sensor.claude_api_statistics_cache_creation_tokens_today` | Cache creation tokens today |
| Cost Today | `sensor.claude_api_statistics_cost_today` | Cost today in USD |
| Requests Today | `sensor.claude_api_statistics_requests_today` | API requests today |

### Sensor Attributes

**All sensors expose:**
- `yesterday`: Yesterday's value for the same metric
- `day_over_day_change`: Percentage change vs. yesterday
- `day_over_day_change_absolute`: Absolute change vs. yesterday

**Token and request sensors also expose:**
- `models`: Per-model breakdown of today's usage

**Models attribute example:**
```yaml
models:
  claude-opus-4-5:
    input_tokens: 1234
    output_tokens: 5678
    cache_read_tokens: 100
    cache_creation_tokens: 50
    requests: 42
  claude-sonnet-4-5:
    input_tokens: 9876
    output_tokens: 5432
    cache_read_tokens: 200
    cache_creation_tokens: 80
    requests: 38
```

## Example Dashboard

A simple entities card:

```yaml
type: entities
title: Claude API Usage
entities:
  - entity: sensor.claude_api_statistics_input_tokens_today
  - entity: sensor.claude_api_statistics_output_tokens_today
  - entity: sensor.claude_api_statistics_cache_read_tokens_today
  - entity: sensor.claude_api_statistics_cost_today
  - entity: sensor.claude_api_statistics_requests_today
```

Use a `statistic` card to view totals over longer periods (week, month):

```yaml
type: horizontal-stack
cards:
  - type: statistic
    entity: sensor.claude_api_statistics_cost_today
    name: Cost This Month
    period:
      calendar:
        period: month
  - type: statistic
    entity: sensor.claude_api_statistics_requests_today
    name: Requests This Week
    period:
      calendar:
        period: week
```

## Example Automations

### Daily Cost Alert

Get notified when today's cost exceeds a threshold:

```yaml
automation:
  - alias: "Claude API: Daily Cost Alert"
    trigger:
      - platform: numeric_state
        entity_id: sensor.claude_api_statistics_cost_today
        above: 5  # Adjust threshold in USD
    action:
      - service: notify.notify
        data:
          title: "Claude API Cost Alert"
          message: "Today's API spend has reached ${{ states('sensor.claude_api_statistics_cost_today') }}"
```

### Daily Usage Report

Send a summary at end of day:

```yaml
automation:
  - alias: "Claude API: Daily Report"
    trigger:
      - platform: time
        at: "23:00:00"
    condition:
      - condition: numeric_state
        entity_id: sensor.claude_api_statistics_requests_today
        above: 0
    action:
      - service: notify.notify
        data:
          title: "Claude API Daily Report"
          message: >
            Today's usage:
            - Requests: {{ states('sensor.claude_api_statistics_requests_today') }}
            - Cost: ${{ states('sensor.claude_api_statistics_cost_today') }}
            - Input tokens: {{ states('sensor.claude_api_statistics_input_tokens_today') }}
```

## API Usage

This integration polls the Anthropic Admin API every **10 minutes**, fetching only yesterday's and today's data:

- `/v1/organizations/usage_report/messages`
- `/v1/organizations/cost_report`

Each poll makes 2 API requests:
- Requests per day: 288 (144 × 2)
- Requests per month: ~8,640

Admin API endpoint calls are typically free or very low cost. Check Anthropic's pricing for current rates.

## How History Works

Sensors represent today's running totals and reset at midnight. Because they use `SensorStateClass.TOTAL` with a `last_reset` timestamp, Home Assistant's recorder correctly treats each day as a separate statistics period. This means:

- The **History** panel shows a daily bar chart automatically
- The **Statistics** / `statistic` card can aggregate by day, week, or month
- No 7-day rolling window calculations are needed — HA handles this natively

## Data Privacy

- Your Admin API key is stored securely in Home Assistant's configuration
- API calls are made directly to Anthropic's servers (`api.anthropic.com`)
- No data is sent to any third parties
- All communication uses HTTPS encryption

## Troubleshooting

### Sensors show "Unavailable"

- Check that your Admin API key is valid
- Verify you have Admin role access in your organization
- Check Home Assistant logs for API errors: **Settings → System → Logs**

### "Invalid API key" error

- Ensure your API key starts with `sk-ant-`
- Only Admin API keys work with this integration; regular API keys will not work

### "Already configured" error

- The integration prevents duplicate entries
- Remove the existing entry first if you need to reconfigure

### API rate limit errors

- The default polling interval is 10 minutes
- To reduce API calls, increase `DEFAULT_SCAN_INTERVAL` in `const.py`

## Support

For issues or questions:
- Check the [GitHub Issues](https://github.com/dbpecka/hacs-claude-stats/issues)
- Review Home Assistant logs for detailed error messages

## License

This integration is provided as-is for personal and organizational use with the Anthropic API.

## Credits

Built for use with the [Anthropic Claude API](https://www.anthropic.com/api).
