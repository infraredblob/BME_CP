# OpenWeatherMap Setup for Polverine Dashboard

To enable weather data correlation in your dashboard:

## 1. Get Free API Key
1. Go to: https://openweathermap.org/api
2. Sign up for free account
3. Get your API key (free tier: 1000 calls/day)

## 2. Configure Location
Edit `polverine_modern_dashboard.py`:

```python
# Update these lines with your API key and location
OPENWEATHER_API_KEY = "your_api_key_here"
LOCATION_LAT = 37.7749    # Your latitude 
LOCATION_LON = -122.4194  # Your longitude
```

## 3. Find Your Coordinates
- Google "my coordinates" or
- Use: https://www.latlong.net/
- Update LOCATION_LAT and LOCATION_LON

## Example Configuration
```python
# San Francisco
OPENWEATHER_API_KEY = "abc123your_key_here"
LOCATION_LAT = 37.7749
LOCATION_LON = -122.4194

# New York
LOCATION_LAT = 40.7128
LOCATION_LON = -74.0060

# London
LOCATION_LAT = 51.5074
LOCATION_LON = -0.1278
```

Weather data will then correlate with your indoor Polverine readings!