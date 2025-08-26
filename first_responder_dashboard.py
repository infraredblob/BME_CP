#!/usr/bin/env python3
"""
First Responder Initiative - Environmental Monitoring Dashboard
Professional interface designed for firefighters and emergency response teams
"""

import dash
from dash import dcc, html, Input, Output
import plotly.graph_objs as go
from plotly.subplots import make_subplots
import plotly.express as px
import serial
import json
import threading
import queue
import time
import requests
import glob
from datetime import datetime, timedelta
from collections import deque
import numpy as np
import pandas as pd
import os
from scipy.signal import savgol_filter
import logging

# Create logs directory if it doesn't exist
os.makedirs('logs', exist_ok=True)

# Setup data logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s,%(message)s',
    handlers=[
        logging.FileHandler('logs/sensor_data.csv'),
        logging.StreamHandler()
    ]
)
data_logger = logging.getLogger('sensor_data')

# Configuration for GPS location
STATION_LAT = 37.393993380568205
STATION_LON = -122.09218792583452
STATION_NAME = "Station Alpha"

class FirstResponderDataHandler:
    def __init__(self):
        # Use pandas DataFrame for proper time series handling
        self.sensor_df = pd.DataFrame(columns=[
            'timestamp', 'temperature', 'humidity', 'pressure', 
            'voc_index', 'pm1', 'pm25', 'pm10'
        ])
        
        self.weather_data = {
            'timestamp': deque(maxlen=24),
            'temperature': deque(maxlen=24),
            'wind_speed': deque(maxlen=24),
            'wind_direction': deque(maxlen=24),
            'wind_gust': deque(maxlen=24),
            'humidity': deque(maxlen=24),
            'conditions': "Loading weather data...",
            'station_id': None
        }
        
        self.data_queue = queue.Queue()
        self.running = False
        self.serial_conn = None
        self.start_time = datetime.now()
        
        # Initialize CSV logging with headers
        self.init_csv_logging()
        
        self.init_weather()
    
    def init_csv_logging(self):
        """Initialize CSV files with proper headers"""
        try:
            # Check if CSV file exists, if not create with headers
            csv_file = 'logs/sensor_data.csv'
            if not os.path.exists(csv_file):
                with open(csv_file, 'w') as f:
                    f.write("sensor_type,timestamp,temperature,humidity,pressure,voc_index,pm1,pm25,pm10\n")
            print(f"CSV logging initialized: {csv_file}")
        except Exception as e:
            print(f"CSV initialization error: {e}")
    
    def log_to_csv(self, sensor_type, timestamp, **data):
        """Log sensor data to CSV file"""
        try:
            csv_file = 'logs/sensor_data.csv'
            with open(csv_file, 'a') as f:
                # Create row with all possible columns
                row_data = [
                    sensor_type,
                    timestamp.isoformat(),
                    data.get('temperature', ''),
                    data.get('humidity', ''),
                    data.get('pressure', ''),
                    data.get('voc_index', ''),
                    data.get('pm1', ''),
                    data.get('pm25', ''),
                    data.get('pm10', '')
                ]
                f.write(','.join(str(x) for x in row_data) + '\n')
        except Exception as e:
            print(f"CSV logging error: {e}")
    
    def init_weather(self):
        """Initialize weather service"""
        try:
            headers = {'User-Agent': 'FirstResponderMonitor emergency@station.gov'}
            url = f"https://api.weather.gov/points/{STATION_LAT},{STATION_LON}"
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                props = data['properties']
                self.nws_office = props['gridId']
                self.nws_grid_x = props['gridX']
                self.nws_grid_y = props['gridY']
                self.forecast_url = props['forecast']
                # Get observation stations URL
                self.obs_stations_url = props.get('observationStations', '')
                print(f"Weather initialized for {STATION_NAME}")
        except Exception as e:
            print(f"Weather service unavailable: {e}")
            self.nws_office = None
    
    def fetch_weather(self):
        """Fetch current weather conditions"""
        if not hasattr(self, 'nws_office') or not self.nws_office:
            return
            
        try:
            headers = {'User-Agent': 'FirstResponderMonitor emergency@station.gov'}
            
            # Get forecast
            if hasattr(self, 'forecast_url'):
                forecast_resp = requests.get(self.forecast_url, headers=headers, timeout=10)
                if forecast_resp.status_code == 200:
                    forecast_data = forecast_resp.json()
                    periods = forecast_data['properties']['periods']
                    if periods:
                        self.weather_data['conditions'] = periods[0]['detailedForecast'][:150]
            
            # Get current conditions from nearest weather station
            if hasattr(self, 'obs_stations_url') and self.obs_stations_url:
                try:
                    # First get list of stations
                    if not hasattr(self, '_station_id'):
                        stations_resp = requests.get(self.obs_stations_url, headers=headers, timeout=10)
                        if stations_resp.status_code == 200:
                            stations_data = stations_resp.json()
                            features = stations_data.get('features', [])
                            if features:
                                # Get first available station
                                self._station_id = features[0]['properties']['stationIdentifier']
                                self.weather_data['station_id'] = self._station_id
                                print(f"Using weather station: {self._station_id}")
                    
                    # Get observations from the station
                    if hasattr(self, '_station_id'):
                        station_url = f"https://api.weather.gov/stations/{self._station_id}/observations/latest"
                        station_resp = requests.get(station_url, headers=headers, timeout=10)
                        
                        if station_resp.status_code == 200:
                            obs_data = station_resp.json()
                            props = obs_data['properties']
                            
                            # Extract wind and weather data
                            temp_c = props.get('temperature', {}).get('value')
                            wind_speed_ms = props.get('windSpeed', {}).get('value')
                            wind_dir_deg = props.get('windDirection', {}).get('value')
                            wind_gust_ms = props.get('windGust', {}).get('value')
                            humidity_pct = props.get('relativeHumidity', {}).get('value')
                            
                            if temp_c is not None:
                                weather_info = {
                                    'temperature': temp_c,
                                    'wind_speed': wind_speed_ms * 3.6 if wind_speed_ms else 0,  # Convert m/s to km/h
                                    'wind_direction': wind_dir_deg if wind_dir_deg else 0,
                                    'wind_gust': wind_gust_ms * 3.6 if wind_gust_ms else 0,
                                    'humidity': humidity_pct if humidity_pct else 50
                                }
                                
                                self.data_queue.put(('weather', weather_info))
                except Exception as e:
                    print(f"Station data fetch error: {e}")
                    
        except Exception as e:
            print(f"Weather fetch error: {e}")
    
    def find_serial_port(self):
        """Auto-detect sensor device"""
        patterns = ['/dev/cu.usbmodem*', '/dev/cu.usbserial-*']
        for pattern in patterns:
            ports = glob.glob(pattern)
            if ports:
                return ports[0]
        return None
    
    def connect_serial(self):
        """Connect to sensor hardware"""
        try:
            port = self.find_serial_port()
            if port:
                self.serial_conn = serial.Serial(port, 115200, timeout=1)
                print(f"Sensor connected: {port}")
                return True
        except Exception as e:
            print(f"Sensor connection failed: {e}")
        return False
    
    def read_serial(self):
        """Read sensor data from hardware"""
        while self.running:
            try:
                if self.serial_conn and self.serial_conn.in_waiting:
                    line = self.serial_conn.readline().decode('utf-8', errors='ignore').strip()
                    if line.startswith('{'):
                        try:
                            data = json.loads(line)
                            self.data_queue.put(('sensor', data))
                        except:
                            pass
                time.sleep(0.1)
            except Exception as e:
                print(f"Sensor read error: {e}")
                time.sleep(1)
    
    
    def weather_thread(self):
        """Weather data collection thread"""
        while self.running:
            self.fetch_weather()
            time.sleep(600)  # Update every 10 minutes
    
    def process_queue(self):
        """Process incoming data"""
        updates = {'sensor': 0, 'weather': 0}
        
        while not self.data_queue.empty():
            try:
                data_type, data = self.data_queue.get_nowait()
                timestamp = datetime.now()
                
                if data_type == 'sensor':
                    # Parse real Polverine JSON format: {"topic":"bmv080","data":{...}} or {"topic":"bme690","data":{...}}
                    topic = data.get('topic', '')
                    sensor_data = data.get('data', {})
                    
                    # Create a new row for the DataFrame
                    new_row = {'timestamp': timestamp}
                    
                    if topic == 'bme690':
                        # BME690 air quality sensor data
                        new_row.update({
                            'temperature': sensor_data.get('T', np.nan),
                            'humidity': sensor_data.get('H', np.nan),
                            'pressure': sensor_data.get('P', np.nan),
                            'voc_index': sensor_data.get('VOC', np.nan)
                        })
                        
                        # Log to CSV file directly
                        csv_data = {k: v for k, v in new_row.items() if k != 'timestamp'}
                        self.log_to_csv('BME690', timestamp, **csv_data)
                        
                    elif topic == 'bmv080':
                        # BMV080 particulate matter sensor data
                        new_row.update({
                            'pm1': sensor_data.get('PM1', np.nan),
                            'pm25': sensor_data.get('PM25', np.nan),
                            'pm10': sensor_data.get('PM10', np.nan)
                        })
                        
                        # Log to CSV file directly
                        csv_data = {k: v for k, v in new_row.items() if k != 'timestamp'}
                        self.log_to_csv('BMV080', timestamp, **csv_data)
                    
                    # Add to DataFrame and keep last 24 hours
                    self.sensor_df = pd.concat([self.sensor_df, pd.DataFrame([new_row])], ignore_index=True)
                    
                    # Keep only last 24 hours of data
                    cutoff_time = timestamp - timedelta(hours=24)
                    self.sensor_df = self.sensor_df[self.sensor_df['timestamp'] > cutoff_time]
                    
                    updates['sensor'] += 1
                    
                elif data_type == 'weather':
                    self.weather_data['timestamp'].append(timestamp)
                    self.weather_data['temperature'].append(data['temperature'])
                    self.weather_data['wind_speed'].append(data['wind_speed'])
                    self.weather_data['wind_direction'].append(data['wind_direction'])
                    self.weather_data['wind_gust'].append(data['wind_gust'])
                    self.weather_data['humidity'].append(data['humidity'])
                    updates['weather'] += 1
                    
            except queue.Empty:
                break
            except Exception as e:
                print(f"Queue processing error: {e}")
        
        return updates
    
    def start(self):
        """Start data collection"""
        self.running = True
        
        if self.connect_serial():
            threading.Thread(target=self.read_serial, daemon=True).start()
            print("Hardware sensor active")
        else:
            print("ERROR: No sensor hardware detected. System requires USB sensor connection.")
            return False
        
        threading.Thread(target=self.weather_thread, daemon=True).start()
        return True
    
    def stop(self):
        """Stop data collection"""
        self.running = False
        if self.serial_conn:
            self.serial_conn.close()

# Initialize data handler
data_handler = FirstResponderDataHandler()

# Create Dash application
app = dash.Dash(__name__)
app.title = "First Responder Initiative - Environmental Monitor"

# Professional white/black styling
app_style = {
    'backgroundColor': '#f5f5f5',
    'color': '#000000',
    'fontFamily': '"Courier New", "Monaco", monospace',
    'fontSize': '13px',
    'margin': '0',
    'padding': '20px',
    'minHeight': '100vh'
}

# Card styling for clean layout
card_style = {
    'backgroundColor': '#ffffff',
    'border': '1px solid #cccccc',
    'borderRadius': '8px',
    'padding': '20px',
    'margin': '10px',
    'boxShadow': '0 2px 4px rgba(0,0,0,0.1)',
    'height': 'auto'
}

status_card_style = {
    **card_style,
    'height': '200px'
}

chart_card_style = {
    **card_style,
    'height': '450px'
}

# Clean dashboard layout with proper spacing
app.layout = html.Div([
    # Header with station info
    html.Div([
        html.Div([
            html.H1("FIRST RESPONDER INITIATIVE", style={
                'color': '#000000', 
                'fontSize': '28px', 
                'fontWeight': 'bold',
                'margin': '0',
                'letterSpacing': '2px'
            }),
            html.P("Environmental Monitoring Dashboard: Smell Sensing", style={
                'color': '#666666',
                'fontSize': '14px',
                'margin': '5px 0 0 0'
            })
        ], style={'flex': '1'}),
        
        html.Div([
            html.Div(id="station-info", style={
                'textAlign': 'right',
                'color': '#666666',
                'fontSize': '12px'
            })
        ])
    ], style={
        'display': 'flex', 
        'alignItems': 'center', 
        'marginBottom': '30px',
        'paddingBottom': '20px',
        'borderBottom': '2px solid #cccccc'
    }),
    
    # Main dashboard grid - 3 columns
    html.Div([
        # Column 1: Current Status & GPS
        html.Div([
            # Current readings
            html.Div([
                html.H3("CURRENT CONDITIONS", style={
                    'color': '#000000', 
                    'fontSize': '16px', 
                    'fontWeight': 'bold',
                    'margin': '0 0 20px 0',
                    'textAlign': 'center'
                }),
                html.Div(id="current-readings")
            ], style=status_card_style),
            
            # GPS Location Map
            html.Div([
                html.H3("STATION LOCATION", style={
                    'color': '#000000', 
                    'fontSize': '16px', 
                    'fontWeight': 'bold',
                    'margin': '0 0 20px 0',
                    'textAlign': 'center'
                }),
                dcc.Graph(id="location-map", config={'displayModeBar': False})
            ], style=chart_card_style)
        ], style={'width': '30%'}),
        
        # Column 2: Environmental Charts
        html.Div([
            # Temperature & Humidity
            html.Div([
                html.H3("ENVIRONMENTAL CONDITIONS", style={
                    'color': '#000000', 
                    'fontSize': '16px', 
                    'fontWeight': 'bold',
                    'margin': '0 0 15px 0'
                }),
                dcc.Graph(id="environmental-chart", config={
                    'displayModeBar': True,
                    'modeBarButtonsToShow': ['zoom2d', 'pan2d', 'select2d', 'lasso2d', 'autoScale2d', 'resetScale2d'],
                    'displaylogo': False
                })
            ], style=chart_card_style),
            
            # Air Quality
            html.Div([
                html.H3("AIR QUALITY ANALYSIS", style={
                    'color': '#000000', 
                    'fontSize': '16px', 
                    'fontWeight': 'bold',
                    'margin': '0 0 15px 0'
                }),
                dcc.Graph(id="air-quality-chart", config={'displayModeBar': False})
            ], style=chart_card_style)
        ], style={'width': '35%'}),
        
        # Column 3: Trends & Weather
        html.Div([
            # Historical trends
            html.Div([
                html.H3("24-HOUR TREND ANALYSIS", style={
                    'color': '#000000', 
                    'fontSize': '16px', 
                    'fontWeight': 'bold',
                    'margin': '0 0 15px 0'
                }),
                dcc.Graph(id="trend-chart", config={'displayModeBar': False})
            ], style=chart_card_style),
            
            # Weather & System Status
            html.Div([
                html.H3("WEATHER CONDITIONS", style={
                    'color': '#000000', 
                    'fontSize': '16px', 
                    'fontWeight': 'bold',
                    'margin': '0 0 15px 0'
                }),
                html.Div(id="weather-info"),
                html.Hr(style={'border': '1px solid #cccccc', 'margin': '15px 0'}),
                html.H4("SYSTEM STATUS", style={
                    'color': '#666666',
                    'fontSize': '14px',
                    'margin': '0 0 10px 0'
                }),
                html.Div(id="system-status")
            ], style=status_card_style)
        ], style={'width': '35%'})
        
    ], style={'display': 'flex', 'gap': '0px'}),
    
    # Auto-refresh interval - faster for real-time updates
    dcc.Interval(id='interval', interval=2000, n_intervals=0),
    dcc.Store(id='data-store')
    
], style=app_style)

# Helper function for converting wind direction to compass
def degrees_to_compass(degrees):
    """Convert wind direction in degrees to compass direction"""
    if degrees is None or degrees < 0:
        return "VAR"
    
    directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
                  "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    
    # Each direction covers 22.5 degrees (360/16)
    index = round(degrees / 22.5) % 16
    return directions[index]

# Helper function for professional time series smoothing
def smooth_timeseries(data, method='savgol', window=11, **kwargs):
    """Apply professional time series smoothing techniques"""
    if len(data) < 5:
        return data
    
    # Convert to numeric and remove NaN/None values
    numeric_data = []
    for x in data:
        try:
            if x is not None and str(x).lower() not in ['nan', 'none', '']:
                numeric_data.append(float(x))
        except (ValueError, TypeError):
            continue
    
    clean_data = np.array(numeric_data)
    if len(clean_data) < 5:
        return data
    
    try:
        if method == 'savgol':
            # Savitzky-Golay filter - preserves features while smoothing
            window = min(window, len(clean_data))
            if window % 2 == 0:
                window -= 1  # Must be odd
            if window < 5:
                window = 5
            poly_order = min(3, window - 1)
            smoothed = savgol_filter(clean_data, window, poly_order)
            
        elif method == 'rolling_mean':
            # Rolling average with pandas
            df_temp = pd.Series(clean_data)
            smoothed = df_temp.rolling(window=window, center=True, min_periods=1).mean().values
            
        elif method == 'ewm':
            # Exponential weighted moving average
            alpha = kwargs.get('alpha', 0.3)
            df_temp = pd.Series(clean_data)
            smoothed = df_temp.ewm(alpha=alpha).mean().values
            
        else:
            return data
        
        # Map back to original indices, preserving None/NaN positions
        result = []
        clean_idx = 0
        for original_val in data:
            try:
                if original_val is None or str(original_val).lower() in ['nan', 'none', '']:
                    result.append(None)
                else:
                    float(original_val)  # Test if numeric
                    if clean_idx < len(smoothed):
                        result.append(smoothed[clean_idx])
                        clean_idx += 1
                    else:
                        result.append(original_val)
            except (ValueError, TypeError):
                result.append(None)
                
        return result
        
    except Exception as e:
        print(f"Smoothing error: {e}")
        return data

def resample_timeseries(df, freq='1T'):
    """Resample time series data for different time scales"""
    if df.empty:
        return df
    
    df_copy = df.copy()
    df_copy.set_index('timestamp', inplace=True)
    
    # Resample with mean for numeric columns
    numeric_cols = df_copy.select_dtypes(include=[np.number]).columns
    resampled = df_copy[numeric_cols].resample(freq).mean()
    resampled.reset_index(inplace=True)
    
    return resampled

# Callbacks for data updates and visualization

@app.callback(Output('data-store', 'data'), Input('interval', 'n_intervals'))
def update_data_store(n):
    """Update central data store"""
    updates = data_handler.process_queue()
    
    # Convert DataFrame to dict for JSON serialization
    sensor_dict = {}
    if not data_handler.sensor_df.empty:
        df = data_handler.sensor_df.copy()
        
        # Ensure timestamp is datetime type
        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df['timestamp'] = df['timestamp'].dt.strftime('%Y-%m-%dT%H:%M:%S.%f')
            
            # Fill NaN values for JSON serialization
            df = df.fillna(0).infer_objects(copy=False)
            sensor_dict = df.to_dict('list')
    
    # Fallback: ensure we have empty lists for all expected keys
    if not sensor_dict:
        sensor_dict = {
            'timestamp': [],
            'temperature': [],
            'humidity': [],
            'pressure': [],
            'voc_index': [],
            'pm1': [],
            'pm25': [],
            'pm10': []
        }
    
    weather_dict = {}
    for key, deque_obj in data_handler.weather_data.items():
        if key == 'timestamp':
            # Handle deque of datetime objects
            weather_dict[key] = [t.isoformat() for t in deque_obj] if deque_obj else []
        elif key in ['conditions', 'station_id']:
            # Handle string/None values directly
            weather_dict[key] = deque_obj
        else:
            # Handle deques of numeric values
            weather_dict[key] = list(deque_obj) if deque_obj is not None else []
    
    return {
        'sensor': sensor_dict,
        'weather': weather_dict,
        'updates': updates,
        'timestamp': datetime.now().isoformat()
    }

@app.callback(Output('station-info', 'children'), Input('data-store', 'data'))
def update_station_info(data):
    """Update station information header"""
    if not data:
        return "Initializing..."
    
    sensor_count = len(data['sensor'].get('timestamp', []))
    uptime = datetime.now() - data_handler.start_time
    
    return [
        html.P(f"{STATION_NAME}", style={'margin': '0', 'fontWeight': 'bold'}),
        html.P(f"GPS: {STATION_LAT:.4f}, {STATION_LON:.4f}", style={'margin': '0'}),
        html.P(f"Readings: {sensor_count} | Uptime: {str(uptime).split('.')[0]}", style={'margin': '0'})
    ]

@app.callback(Output('current-readings', 'children'), Input('data-store', 'data'))
def update_current_readings(data):
    """Display current sensor readings"""
    if not data or not data.get('sensor', {}).get('timestamp'):
        return html.P("SENSORS OFFLINE", style={'color': '#000000', 'textAlign': 'center', 'fontSize': '18px'})
    
    sensor = data['sensor']
    if not sensor['timestamp']:
        return html.P("CONNECTING...", style={'color': '#666666', 'textAlign': 'center'})
    
    # Get latest values safely
    def get_latest_value(data_list, default=0):
        if data_list and len(data_list) > 0:
            val = data_list[-1]
            try:
                return float(val) if val is not None else default
            except (ValueError, TypeError):
                return default
        return default
    
    latest = {
        'temp': get_latest_value(sensor.get('temperature', []), 0),
        'humidity': get_latest_value(sensor.get('humidity', []), 0),
        'pressure': get_latest_value(sensor.get('pressure', []), 1013),
        'voc': get_latest_value(sensor.get('voc_index', []), 0),
        'pm25': get_latest_value(sensor.get('pm25', []), 0)
    }
    
    # Determine alert levels
    def get_status_color(param, value):
        if param == 'temp':
            if value > 35: return '#ff6b6b'  # High
            elif value < 5: return '#3498db'  # Cold
            else: return '#2ecc71'  # Normal
        elif param == 'pm25':
            if value > 35: return '#ff6b6b'  # Unhealthy
            elif value > 15: return '#f39c12'  # Moderate
            else: return '#2ecc71'  # Good
        elif param == 'voc':
            if value > 200: return '#ff6b6b'  # High
            elif value > 150: return '#f39c12'  # Elevated
            else: return '#2ecc71'  # Normal
        else:
            return '#2ecc71'
    
    reading_style = {
        'display': 'flex',
        'justifyContent': 'space-between',
        'alignItems': 'center',
        'margin': '8px 0',
        'padding': '8px',
        'backgroundColor': '#f8f8f8',
        'borderRadius': '4px',
        'border': '1px solid #e0e0e0'
    }
    
    return html.Div([
        html.Div([
            html.Span("Temperature", style={'fontSize': '12px'}),
            html.Span(f"{latest['temp']:.1f}°C", style={
                'fontWeight': 'bold', 
                'fontSize': '16px',
                'color': get_status_color('temp', latest['temp'])
            })
        ], style=reading_style),
        
        html.Div([
            html.Span("Humidity", style={'fontSize': '12px'}),
            html.Span(f"{latest['humidity']:.0f}%", style={
                'fontWeight': 'bold', 
                'fontSize': '16px',
                'color': '#000000'
            })
        ], style=reading_style),
        
        html.Div([
            html.Span("Pressure", style={'fontSize': '12px'}),
            html.Span(f"{latest['pressure']:.0f} hPa", style={
                'fontWeight': 'bold', 
                'fontSize': '16px',
                'color': '#000000'
            })
        ], style=reading_style),
        
        html.Div([
            html.Span("VOC Index", style={'fontSize': '12px'}),
            html.Span(f"{latest['voc']:.0f}", style={
                'fontWeight': 'bold', 
                'fontSize': '16px',
                'color': get_status_color('voc', latest['voc'])
            })
        ], style=reading_style),
        
        html.Div([
            html.Span("PM2.5", style={'fontSize': '12px'}),
            html.Span(f"{latest['pm25']:.1f} μg/m³", style={
                'fontWeight': 'bold', 
                'fontSize': '16px',
                'color': get_status_color('pm25', latest['pm25'])
            })
        ], style=reading_style)
    ])

@app.callback(Output('location-map', 'figure'), Input('data-store', 'data'))
def update_location_map(data):
    """Display GPS location on map"""
    fig = go.Figure()
    
    # Add station marker
    fig.add_trace(go.Scattermap(
        lat=[STATION_LAT],
        lon=[STATION_LON],
        mode='markers',
        marker=dict(
            size=15,
            color='#000000'
        ),
        text=[f"{STATION_NAME}<br>Environmental Monitor"],
        hoverinfo='text'
    ))
    
    fig.update_layout(
        map=dict(
            style="open-street-map",
            center=dict(lat=STATION_LAT, lon=STATION_LON),
            zoom=12
        ),
        height=350,
        margin=dict(l=0, r=0, t=0, b=0),
        paper_bgcolor='#ffffff',
        plot_bgcolor='#ffffff'
    )
    
    return fig

@app.callback(Output('environmental-chart', 'figure'), Input('data-store', 'data'))
def update_environmental_chart(data):
    """Clean environmental conditions chart"""
    if not data or not data.get('sensor', {}).get('timestamp'):
        # Return empty figure with message
        fig = go.Figure()
        fig.add_annotation(
            text="Waiting for sensor data...",
            xref="paper", yref="paper",
            x=0.5, y=0.5, showarrow=False,
            font=dict(size=16, color="#666666")
        )
        fig.update_layout(height=480, plot_bgcolor='#ffffff', paper_bgcolor='#ffffff')
        return fig
    
    sensor = data['sensor']
    timestamps_raw = sensor.get('timestamp', [])
    
    if not timestamps_raw:
        return go.Figure()
        
    # Show more data for better trend analysis
    data_points = min(720, len(timestamps_raw))
    try:
        timestamps = [datetime.fromisoformat(t) for t in timestamps_raw[-data_points:]]
    except (ValueError, TypeError):
        return go.Figure()
    
    if not timestamps:
        return go.Figure()
    
    # Create clean subplots
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=['Temperature (°C)', 'Humidity (%)', 'Pressure (hPa)', 'VOC Index'],
        vertical_spacing=0.15,
        horizontal_spacing=0.15
    )
    
    # Temperature - thick black line for primary parameter
    temps = sensor['temperature'][-data_points:] if sensor['temperature'] else []
    if temps:
        temps_smooth = smooth_timeseries(temps, method='savgol', window=15)
        fig.add_trace(go.Scatter(
            x=timestamps, y=temps_smooth,
            line=dict(color='#000000', width=3),
            name='Temperature',
            hovertemplate='%{y:.2f}°C<extra></extra>'
        ), row=1, col=1)
        # More intelligent temperature range
        temp_min, temp_max = min(temps_smooth), max(temps_smooth)
        temp_range = max(2, temp_max - temp_min)  # Minimum 2°C range
        padding = temp_range * 0.15  # 15% padding
        fig.update_yaxes(range=[temp_min - padding, temp_max + padding], row=1, col=1)
    
    # Humidity - medium thickness
    humidity = sensor['humidity'][-data_points:] if sensor['humidity'] else []
    if humidity:
        humidity_smooth = smooth_timeseries(humidity, method='savgol', window=11)
        fig.add_trace(go.Scatter(
            x=timestamps, y=humidity_smooth,
            line=dict(color='#1f77b4', width=2),
            name='Humidity',
            hovertemplate='%{y:.1f}%<extra></extra>'
        ), row=1, col=2)
        # Set humidity range with some padding
        hum_min, hum_max = min(humidity_smooth), max(humidity_smooth)
        hum_range = max(10, hum_max - hum_min)  # At least 10% range
        padding = hum_range * 0.1
        fig.update_yaxes(range=[max(0, hum_min - padding), min(100, hum_max + padding)], row=1, col=2)
    
    # Pressure - medium thickness
    pressure = sensor['pressure'][-data_points:] if sensor['pressure'] else []
    if pressure:
        pressure_smooth = smooth_timeseries(pressure, method='savgol', window=21)
        fig.add_trace(go.Scatter(
            x=timestamps, y=pressure_smooth,
            line=dict(color='#2ca02c', width=2),
            name='Pressure',
            hovertemplate='%{y:.1f} hPa<extra></extra>'
        ), row=2, col=1)
        # Set pressure range based on smoothed data
        press_min, press_max = min(pressure_smooth), max(pressure_smooth)
        press_range = max(5, press_max - press_min)  # At least 5 hPa range
        padding = press_range * 0.2  # 20% padding for pressure
        fig.update_yaxes(range=[press_min - padding, press_max + padding], row=2, col=1)
    
    # VOC - thinner line
    voc = sensor['voc_index'][-data_points:] if sensor['voc_index'] else []
    if voc:
        voc_smooth = smooth_timeseries(voc, method='savgol', window=11)
        fig.add_trace(go.Scatter(
            x=timestamps, y=voc_smooth,
            line=dict(color='#ff7f0e', width=1.5),
            name='VOC',
            hovertemplate='VOC: %{y:.0f}<extra></extra>'
        ), row=2, col=2)
        # Smart VOC range based on data
        voc_max = max(voc_smooth)
        y_max = max(200, voc_max * 1.3)  # At least 200, or 30% above max
        fig.update_yaxes(range=[0, y_max], row=2, col=2)
    
    fig.update_layout(
        height=480,  # Taller for range selector
        plot_bgcolor='#ffffff',
        paper_bgcolor='#ffffff',
        font=dict(color='#000000', size=10, family='Courier New'),
        showlegend=True,
        legend=dict(x=0.02, y=0.98, bgcolor='rgba(255,255,255,0.9)'),
        margin=dict(l=60, r=60, t=80, b=120),  # More space for range selector
        
        # Professional dragmode
        dragmode='zoom',
        selectdirection='d',
        
        # Add range selector and slider for time navigation
        annotations=[
            dict(
                text="Use range selector above or drag to zoom. Double-click to reset.",
                showarrow=False,
                xref="paper", yref="paper",
                x=0.5, y=-0.15,
                xanchor='center', yanchor='top',
                font=dict(size=10, color='#666666')
            )
        ]
    )
    
    # Add range selector to all x-axes
    for i in range(1, 5):
        if i == 1:
            # Only add range selector to first subplot
            fig.update_xaxes(
                showgrid=True, 
                gridcolor='#e0e0e0',
                rangeselector=dict(
                    buttons=list([
                        dict(count=30, label="30M", step="minute", stepmode="backward"),
                        dict(count=1, label="1H", step="hour", stepmode="backward"),
                        dict(count=6, label="6H", step="hour", stepmode="backward"),
                        dict(count=12, label="12H", step="hour", stepmode="backward"),
                        dict(step="all", label="ALL")
                    ]),
                    bgcolor='rgba(255,255,255,0.8)',
                    bordercolor='#cccccc',
                    borderwidth=1,
                    x=0.5,
                    y=1.15
                ),
                row=1, col=1
            )
        else:
            fig.update_xaxes(showgrid=True, gridcolor='#e0e0e0', row=(i-1)//2 + 1, col=(i-1)%2 + 1)
    
    fig.update_xaxes(showgrid=True, gridcolor='#e0e0e0', tickfont=dict(size=8, family='Courier New'))
    fig.update_yaxes(showgrid=True, gridcolor='#e0e0e0', tickfont=dict(size=8, family='Courier New'))
    
    return fig

@app.callback(Output('air-quality-chart', 'figure'), Input('data-store', 'data'))
def update_air_quality_chart(data):
    """Air quality particulate matter chart"""
    if not data or not data.get('sensor', {}).get('timestamp'):
        return go.Figure()
    
    sensor = data['sensor']
    timestamps = [datetime.fromisoformat(t) for t in sensor['timestamp'][-200:]]  # Last 3+ hours for long-term trend
    
    if not timestamps:
        return go.Figure()
    
    fig = go.Figure()
    
    # PM data with distinct colors and line styles for clarity
    pm1 = sensor['pm1'][-200:] if sensor['pm1'] else []
    pm25 = sensor['pm25'][-200:] if sensor['pm25'] else []
    pm10 = sensor['pm10'][-200:] if sensor['pm10'] else []
    
    if pm1:
        pm1_smooth = smooth_timeseries(pm1, method='savgol', window=15)
        fig.add_trace(go.Scatter(
            x=timestamps, y=pm1_smooth,
            name='PM1.0',
            line=dict(color='#1f77b4', width=3, dash='solid'),  # Blue, solid line
            hovertemplate='PM1.0: %{y:.1f} μg/m³<br>Time: %{x}<extra></extra>'
        ))
    
    if pm25:
        pm25_smooth = smooth_timeseries(pm25, method='savgol', window=15)
        fig.add_trace(go.Scatter(
            x=timestamps, y=pm25_smooth,
            name='PM2.5',
            line=dict(color='#ff7f0e', width=3, dash='dash'),  # Orange, dashed line
            hovertemplate='PM2.5: %{y:.1f} μg/m³<br>Time: %{x}<extra></extra>'
        ))
    
    if pm10:
        pm10_smooth = smooth_timeseries(pm10, method='savgol', window=15)
        fig.add_trace(go.Scatter(
            x=timestamps, y=pm10_smooth,
            name='PM10',
            line=dict(color='#d62728', width=3, dash='dot'),  # Red, dotted line
            hovertemplate='PM10: %{y:.1f} μg/m³<br>Time: %{x}<extra></extra>'
        ))
    
    # Set PM range based on data with reasonable limits
    all_pm_data = []
    if pm1: all_pm_data.extend(pm1)
    if pm25: all_pm_data.extend(pm25) 
    if pm10: all_pm_data.extend(pm10)
    
    if all_pm_data:
        pm_max = max(all_pm_data)
        y_max = max(100, pm_max * 1.2)  # At least 100, or 20% above max value
    else:
        y_max = 100
    
    fig.update_layout(
        height=420,
        plot_bgcolor='#ffffff',
        paper_bgcolor='#ffffff',
        font=dict(color='#000000', size=11, family='Courier New'),
        legend=dict(x=0.02, y=0.98, bgcolor='rgba(255,255,255,0.9)'),
        margin=dict(l=60, r=30, t=70, b=80),
        yaxis_title="Concentration (μg/m³)",
        yaxis=dict(range=[0, y_max]),
        
        # Professional interaction
        dragmode='zoom',
        hovermode='x unified',
        
        # Time range selector
        xaxis=dict(
            title='Time',
            showgrid=True,
            gridcolor='#e0e0e0',
            rangeselector=dict(
                buttons=list([
                    dict(count=30, label="30M", step="minute", stepmode="backward"),
                    dict(count=1, label="1H", step="hour", stepmode="backward"),
                    dict(count=6, label="6H", step="hour", stepmode="backward"),
                    dict(count=12, label="12H", step="hour", stepmode="backward"),
                    dict(step="all", label="ALL DATA")
                ]),
                bgcolor='rgba(255,255,255,0.8)',
                bordercolor='#cccccc',
                borderwidth=1
            )
        )
    )
    
    fig.update_yaxes(showgrid=True, gridcolor='#e0e0e0')
    
    return fig

@app.callback(Output('trend-chart', 'figure'), Input('data-store', 'data'))
def update_trend_chart(data):
    """24-hour trend analysis"""
    if not data or not data.get('sensor', {}).get('timestamp'):
        return go.Figure()
    
    sensor = data['sensor']
    all_timestamps = [datetime.fromisoformat(t) for t in sensor['timestamp']]
    
    if not all_timestamps:
        return go.Figure()
    
    fig = go.Figure()
    
    # Show key parameters with strong smoothing for long-term trends
    if sensor['temperature'] and sensor['pm25']:
        # Apply heavy smoothing to show clear long-term trends
        temps = sensor['temperature']
        pm25_data = sensor['pm25']
        
        if len(temps) > 20:
            # Temperature - heavily smoothed for trend clarity
            temps_smooth = smooth_timeseries(temps, method='savgol', window=20)
            fig.add_trace(go.Scatter(
                x=all_timestamps, y=temps_smooth,
                name='Temperature Trend',
                line=dict(color='#000000', width=3)
            ))
            
            # PM2.5 - heavily smoothed for trend clarity  
            pm25_smooth = smooth_timeseries(pm25_data, method='savgol', window=20)
            fig.add_trace(go.Scatter(
                x=all_timestamps, y=pm25_smooth,
                name='PM2.5 Trend',
                line=dict(color='#000000', width=2, dash='dot')
            ))
    
    fig.update_layout(
        height=380,
        plot_bgcolor='#ffffff',
        paper_bgcolor='#ffffff',
        font=dict(color='#000000', size=11, family='Courier New'),
        legend=dict(x=0.02, y=0.98),
        margin=dict(l=50, r=20, t=30, b=40),
        yaxis_title="Long-term Trends",
        transition=dict(duration=500, easing='cubic-in-out')
    )
    
    fig.update_xaxes(showgrid=True, gridcolor='#e0e0e0')
    fig.update_yaxes(showgrid=True, gridcolor='#e0e0e0')
    
    return fig

@app.callback(Output('weather-info', 'children'), Input('data-store', 'data'))
def update_weather_info(data):
    """Weather conditions display"""
    if not data:
        return html.P("Weather data loading...", style={'color': '#666666'})
    
    weather = data['weather']
    conditions = weather.get('conditions', 'No current conditions available')
    
    latest_weather = {}
    if weather.get('temperature') and weather.get('wind_speed'):
        latest_weather = {
            'temp': weather['temperature'][-1],
            'wind': weather['wind_speed'][-1],
            'wind_dir': weather.get('wind_direction', [0])[-1] if weather.get('wind_direction') else 0,
            'wind_gust': weather.get('wind_gust', [0])[-1] if weather.get('wind_gust') else 0,
            'humidity': weather['humidity'][-1]
        }
    
    weather_style = {
        'backgroundColor': '#f8f8f8',
        'padding': '10px',
        'borderRadius': '4px',
        'margin': '5px 0',
        'border': '1px solid #e0e0e0'
    }
    
    return html.Div([
        html.Div([
            html.P(f"External: {latest_weather.get('temp', '--'):.1f}°C", style={'margin': '0'}),
            html.P(f"Wind: {latest_weather.get('wind', '--'):.1f} km/h {degrees_to_compass(latest_weather.get('wind_dir', 0))}", style={'margin': '0'}),
            html.P(f"Gusts: {latest_weather.get('wind_gust', '--'):.1f} km/h" if latest_weather.get('wind_gust', 0) > 0 else "Gusts: None", style={'margin': '0'}),
            html.P(f"Humidity: {latest_weather.get('humidity', '--'):.0f}%", style={'margin': '0'})
        ], style=weather_style) if latest_weather else html.P("Weather unavailable", style={'color': '#666666'}),
        
        html.P(conditions, style={
            'fontSize': '11px',
            'color': '#666666',
            'marginTop': '10px',
            'lineHeight': '1.4'
        })
    ])

@app.callback(Output('system-status', 'children'), Input('data-store', 'data'))
def update_system_status(data):
    """System status information"""
    if not data:
        return html.P("System initializing...", style={'color': '#666666'})
    
    sensor_count = len(data['sensor'].get('timestamp', []))
    weather_count = len(data['weather'].get('timestamp', []))
    last_update = data.get('timestamp', '')[:19] if data.get('timestamp') else 'Never'
    
    status_items = [
        f"Sensor readings: {sensor_count}",
        f"Weather updates: {weather_count}",
        f"Last update: {last_update.split('T')[1] if 'T' in last_update else last_update}",
        f"Status: {'ACTIVE' if sensor_count > 10 else 'STANDBY'}"
    ]
    
    return html.Div([
        html.P(item, style={
            'margin': '4px 0', 
            'fontSize': '11px',
            'color': '#2ecc71' if 'ACTIVE' in item else '#cccccc'
        }) for item in status_items
    ])

if __name__ == '__main__':
    print("First Responder Initiative - Environmental Monitoring Dashboard")
    print("==============================================================")
    print(f"Station: {STATION_NAME}")
    print(f"Location: {STATION_LAT:.6f}, {STATION_LON:.6f}")
    print("Initializing sensors and weather data...")
    
    if not data_handler.start():
        print("CRITICAL ERROR: Unable to initialize sensor hardware.")
        print("Please connect USB sensor device and restart.")
        exit(1)
    
    try:
        print("\nDashboard available at: http://localhost:8053")
        print("Designed for firefighters and emergency response teams")
        app.run(debug=False, host='0.0.0.0', port=8053)
    except KeyboardInterrupt:
        print("\nShutting down dashboard...")
    finally:
        data_handler.stop()
        print("Dashboard stopped")