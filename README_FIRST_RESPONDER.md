# First Responder Initiative - Environmental Monitoring Dashboard

## Overview
This is a professional environmental monitoring dashboard designed specifically for firefighters and emergency response teams. It replaces the crowded, difficult-to-read interface with a clean, organized display suitable for emergency situations.

## Key Improvements Made

### 1. Clean Visual Design
- **Dark theme** suitable for emergency response environments
- **High contrast colors** for better visibility
- **Professional typography** with monospace fonts
- **Proper spacing** between components to reduce visual clutter

### 2. Better Layout Organization
- **3-column grid layout** instead of overlapping charts
- **Logical grouping** of related information
- **Current conditions** prominently displayed
- **Clear section headers** with consistent styling

### 3. GPS Location Integration
- **Interactive map** showing station location
- **Coordinates display** for precise positioning
- **Station identification** for multi-unit coordination

### 4. Enhanced Data Visualization
- **Separated charts** instead of overlapping plots
- **Color-coded alerts** for dangerous conditions
- **Smooth line rendering** for better trend analysis
- **Appropriate time scales** for different data types

### 5. First Responder Features
- **Alert-level color coding** for critical parameters
- **Station identification** and GPS coordinates
- **Real-time status indicators**
- **Weather integration** for operational context
- **24-hour trend analysis** for pattern recognition

## How to Run

```bash
# Install required dependencies (if not already installed)
pip install dash plotly pyserial requests numpy

# Start the dashboard
python3 first_responder_dashboard.py
```

The dashboard will be available at: http://localhost:8050

## Dashboard Sections

### Left Column: Current Status
- **Current Conditions**: Real-time sensor readings with color-coded alerts
- **Station Location**: Interactive GPS map showing precise coordinates

### Middle Column: Environmental Data
- **Environmental Conditions**: Temperature, humidity, pressure, VOC levels
- **Air Quality Analysis**: PM1.0, PM2.5, PM10 particulate matter

### Right Column: Analysis & Context
- **24-Hour Trend Analysis**: Long-term pattern visualization
- **Weather Conditions**: External weather data and forecast
- **System Status**: Operational information and diagnostics

## Alert Levels
- **Green**: Normal/Safe conditions
- **Yellow**: Elevated/Caution levels
- **Red**: High/Dangerous conditions

## Configuration
Edit these variables in the script to customize for your location:
- `STATION_LAT`: Your station's latitude
- `STATION_LON`: Your station's longitude  
- `STATION_NAME`: Your station identifier

## Technical Notes
- Automatically detects connected Polverine sensors
- Falls back to demonstration data if no hardware is connected
- Integrates with National Weather Service for local conditions
- Updates every 5 seconds for real-time monitoring
- Designed for 24/7 operation in emergency response environments

## Differences from Original Dashboard
1. **Eliminated visual clutter** - No more overlapping charts
2. **Added GPS mapping** - Shows precise station location
3. **Professional styling** - Dark theme suitable for emergency use
4. **Better organization** - Logical grouping of related data
5. **Alert system** - Color-coded warnings for dangerous conditions
6. **First responder focus** - Designed specifically for firefighting operations