# Wildfire Detection Dashboard Instructions

## Overview
This project contains two dashboards for environmental monitoring using the Polverine sensor system:

1. **`first_responder_dashboard.py`** - Original dashboard (now fixed)
2. **`wildfire_detection_dashboard.py`** - New professional wildfire detection dashboard

## Polverine Sensor
- **BlackIoT Polverine**: ESP32-S3 based environmental monitoring board
- **BME690 sensor**: Temperature, humidity, pressure, IAQ, CO2, VOC
- **BMV080 sensor**: Particulate matter (PM1.0, PM2.5, PM10)
- **Connection**: USB-C cable at 115200 baud

## Quick Start

### 1. Fix Original Dashboard
The original dashboard has been fixed with these issues resolved:
- Weather data TypeError at line 632
- Undefined smooth_data function error

Run it with:
```bash
python3 first_responder_dashboard.py
```
- Available at: http://localhost:8053

### 2. New Wildfire Detection Dashboard (Recommended)
Professional investor-ready dashboard with:
- Real-time wildfire risk assessment
- Modern Bootstrap UI with white background
- Advanced data visualization
- Smoke detection algorithms
- Professional styling for demos

Run it with:
```bash
python3 wildfire_detection_dashboard.py
```
- Available at: http://localhost:8080

## Features

### Wildfire Detection Dashboard
- **Real-time Risk Assessment**: Calculates wildfire risk based on environmental data
- **Smoke Detection**: Analyzes PM2.5/PM10 ratios to detect smoke vs dust
- **Professional UI**: Clean white background with Bootstrap components
- **Interactive Maps**: OpenStreetMap integration with risk indicators
- **Data Persistence**: SQLite database for historical data
- **Simulation Mode**: Works without physical sensor for demos

### Risk Calculation Algorithm
The dashboard uses a sophisticated algorithm that combines:
- **Fire Weather Index**: Temperature, humidity, wind conditions
- **Smoke Detection Score**: PM concentrations and ratios
- **VOC Anomaly Detection**: Spikes indicating combustion

Risk levels:
- **CRITICAL** (80-100%): Immediate fire danger
- **HIGH** (60-79%): High fire risk
- **MODERATE** (40-59%): Moderate conditions
- **LOW** (20-39%): Low risk
- **MINIMAL** (0-19%): Minimal risk

## Data Format
The Polverine sensor sends JSON data via serial:
```json
{"topic":"bme690","data":{"T":23.5,"H":45.2,"P":1013.25,"IAQ":50,"CO2":500,"VOC":0.5}}
{"topic":"bmv080","data":{"PM1":10,"PM25":15,"PM10":20,"T":23.5}}
```

## Dependencies
Already installed in your environment:
- dash (3.2.0)
- dash-bootstrap-components (2.0.4)
- plotly (6.2.0)
- pandas, numpy, scipy
- sqlite3 (built-in)

## Usage for Investor Demo

1. Connect Polverine sensor via USB-C
2. Run the wildfire dashboard:
   ```bash
   python3 wildfire_detection_dashboard.py
   ```
3. Open http://localhost:8080 in browser
4. Dashboard will show:
   - Live sensor readings
   - Real-time risk assessment
   - Professional visualizations
   - Interactive maps
   - System status

If no sensor is connected, the dashboard runs in simulation mode with realistic data.

## File Structure
```
BME_CP/
├── wildfire_detection_dashboard.py  # New professional dashboard
├── first_responder_dashboard.py     # Original dashboard (fixed)
├── polverine_sensor_monitor.py      # Sensor testing utility
├── data/
│   └── wildfire_data.db             # SQLite database
├── logs/
│   ├── wildfire_dashboard.log       # Dashboard logs
│   └── sensor_data.csv              # CSV data export
└── Polverine/                       # Sensor firmware and docs
```

## Troubleshooting

### Sensor Connection Issues
- Check USB-C cable connection
- Verify sensor appears as "USB JTAG/serial debug unit" in device list
- Use `python3 polverine_sensor_monitor.py` to test sensor directly

### Dashboard Issues
- Ensure all dependencies are installed
- Check logs in `logs/wildfire_dashboard.log`
- Verify port 8080 is available

### Map Not Showing
- Check internet connection (OpenStreetMap requires internet)
- Verify coordinates are valid

## Demo Highlights for Investors

1. **Real-time Monitoring**: Live sensor data updates every 5 seconds
2. **AI-Powered Risk Assessment**: Advanced algorithms detect fire conditions
3. **Early Warning System**: Visual and numerical alerts for fire risk
4. **Professional UI**: Clean, investor-ready interface
5. **Data Persistence**: Historical data storage and analysis
6. **Scalable Architecture**: Designed for multiple sensor deployments

The dashboard demonstrates a complete wildfire early detection system suitable for deployment in fire-prone areas, providing critical early warning capabilities for emergency responders and communities.