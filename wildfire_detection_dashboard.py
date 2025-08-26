#!/usr/bin/env python3
"""
Wildfire Detection Dashboard - Professional Investor Demo
Real-time environmental monitoring for early wildfire detection using Polverine sensor data
"""

import dash
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc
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
import sqlite3
from datetime import datetime, timedelta
from collections import deque
import numpy as np
import pandas as pd
import os
from scipy.signal import savgol_filter
import logging

# Configuration
STATION_LAT = 37.393993380568205
STATION_LON = -122.09218792583452
STATION_NAME = "Wildfire Detection Station Alpha"
COMPANY_NAME = "FireGuard Systems"

# Create directories
os.makedirs('data', exist_ok=True)
os.makedirs('logs', exist_ok=True)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/wildfire_dashboard.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class WildfireRiskCalculator:
    """Advanced wildfire risk assessment based on environmental data"""
    
    @staticmethod
    def calculate_fire_weather_index(temp, humidity, wind_speed=0):
        """Calculate Fire Weather Index based on temperature, humidity, and wind"""
        if temp is None or humidity is None:
            return 0
        
        # Normalize factors (0-100 scale)
        temp_factor = min(100, max(0, (temp - 10) * 2))  # 10°C = 0, 60°C = 100
        humidity_factor = max(0, 100 - humidity)  # 100% = 0, 0% = 100
        wind_factor = min(100, wind_speed * 3)  # 0 km/h = 0, 33+ km/h = 100
        
        # Weighted combination
        fwi = (temp_factor * 0.4 + humidity_factor * 0.5 + wind_factor * 0.1)
        return min(100, fwi)
    
    @staticmethod
    def calculate_smoke_detection_score(pm1, pm25, pm10):
        """Detect smoke patterns from particulate matter readings"""
        if None in [pm1, pm25, pm10]:
            return 0
        
        # Smoke typically has higher PM2.5/PM10 ratio than dust
        pm25_pm10_ratio = pm25 / max(pm10, 1)  # Avoid division by zero
        
        # Score based on concentrations and ratios
        concentration_score = min(100, (pm25 / 35) * 100)  # WHO unhealthy level = 35
        ratio_score = min(100, pm25_pm10_ratio * 100)  # Higher ratio = more likely smoke
        
        return min(100, (concentration_score * 0.7 + ratio_score * 0.3))
    
    @staticmethod
    def calculate_voc_anomaly_score(voc_current, voc_baseline=100):
        """Detect VOC spikes indicating combustion"""
        if voc_current is None:
            return 0
        
        # Score based on deviation from baseline
        if voc_current > voc_baseline:
            return min(100, ((voc_current - voc_baseline) / voc_baseline) * 100)
        return 0
    
    @classmethod
    def calculate_wildfire_risk(cls, sensor_data, weather_data=None):
        """Calculate overall wildfire risk index (0-100)"""
        if sensor_data is None or sensor_data.empty:
            return 0, "No Data"
        
        # Get latest readings
        latest = sensor_data.iloc[-1] if not sensor_data.empty else {}
        
        temp = latest.get('temperature', 20)
        humidity = latest.get('humidity', 50)
        pm1 = latest.get('pm1', 0)
        pm25 = latest.get('pm25', 0)
        pm10 = latest.get('pm10', 0)
        voc = latest.get('voc_index', 100)
        
        # Calculate component scores
        fire_weather = cls.calculate_fire_weather_index(temp, humidity)
        smoke_score = cls.calculate_smoke_detection_score(pm1, pm25, pm10)
        voc_score = cls.calculate_voc_anomaly_score(voc)
        
        # Combined risk with weights
        risk_score = (fire_weather * 0.3 + smoke_score * 0.5 + voc_score * 0.2)
        
        # Risk levels
        if risk_score >= 80:
            level = "CRITICAL"
        elif risk_score >= 60:
            level = "HIGH"
        elif risk_score >= 40:
            level = "MODERATE"
        elif risk_score >= 20:
            level = "LOW"
        else:
            level = "MINIMAL"
        
        return round(risk_score, 1), level

class WildfireDataHandler:
    """Enhanced data handler for wildfire detection"""
    
    def __init__(self):
        self.sensor_df = pd.DataFrame()
        self.weather_data = {
            'timestamp': deque(maxlen=24),
            'temperature': deque(maxlen=24),
            'wind_speed': deque(maxlen=24),
            'wind_direction': deque(maxlen=24),
            'humidity': deque(maxlen=24),
            'conditions': "Initializing...",
            'station_id': None
        }
        
        self.data_queue = queue.Queue()
        self.running = False
        self.serial_conn = None
        self.start_time = datetime.now()
        
        # Raw data storage for debug display
        self.raw_sensor_data = deque(maxlen=50)  # Last 50 raw sensor readings
        
        # Initialize database
        self.init_database()
        
        # Load historical data on startup
        self.load_historical_data()
        
        # Risk calculator
        self.risk_calculator = WildfireRiskCalculator()
        
        # Start weather monitoring
        self.init_weather()
        
        # Start weather thread immediately
        threading.Thread(target=self.weather_thread, daemon=True).start()
    
    def init_database(self):
        """Initialize SQLite database for data persistence"""
        try:
            conn = sqlite3.connect('data/wildfire_data.db')
            cursor = conn.cursor()
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS sensor_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    temperature REAL,
                    humidity REAL,
                    pressure REAL,
                    voc_index REAL,
                    pm1 REAL,
                    pm25 REAL,
                    pm10 REAL,
                    wildfire_risk REAL,
                    risk_level TEXT
                )
            ''')
            
            conn.commit()
            conn.close()
            logger.info("Database initialized successfully")
        except Exception as e:
            logger.error(f"Database initialization error: {e}")
    
    def save_to_database(self, data):
        """Save sensor data to database"""
        try:
            conn = sqlite3.connect('data/wildfire_data.db')
            cursor = conn.cursor()
            
            risk_score, risk_level = self.risk_calculator.calculate_wildfire_risk(
                self.sensor_df.tail(1) if not self.sensor_df.empty else pd.DataFrame()
            )
            
            cursor.execute('''
                INSERT INTO sensor_readings 
                (timestamp, temperature, humidity, pressure, voc_index, pm1, pm25, pm10, wildfire_risk, risk_level)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                data['timestamp'].isoformat(),
                data.get('temperature'),
                data.get('humidity'),
                data.get('pressure'),
                data.get('voc_index'),
                data.get('pm1'),
                data.get('pm25'),
                data.get('pm10'),
                risk_score,
                risk_level
            ))
            
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Database save error: {e}")
    
    def load_historical_data(self, hours_back=168):  # 7 days by default
        """Load historical data from database on startup"""
        try:
            conn = sqlite3.connect('data/wildfire_data.db')
            
            # Calculate time range
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=hours_back)
            
            query = '''
                SELECT timestamp, temperature, humidity, pressure, voc_index, 
                       pm1, pm25, pm10, wildfire_risk, risk_level
                FROM sensor_readings 
                WHERE timestamp >= ? 
                ORDER BY timestamp
            '''
            
            historical_df = pd.read_sql_query(query, conn, params=(start_time.isoformat(),))
            conn.close()
            
            if not historical_df.empty:
                historical_df['timestamp'] = pd.to_datetime(historical_df['timestamp'])
                self.sensor_df = historical_df
                logger.info(f"Loaded {len(historical_df)} historical records from database")
            else:
                logger.info("No historical data found - starting fresh")
                
        except Exception as e:
            logger.error(f"Error loading historical data: {e}")
    
    def init_weather(self):
        """Initialize weather service"""
        try:
            headers = {'User-Agent': 'WildfireDetectionSystem fire@guard.systems'}
            url = f"https://api.weather.gov/points/{STATION_LAT},{STATION_LON}"
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                props = data['properties']
                self.nws_office = props['gridId']
                self.forecast_url = props['forecast']
                self.obs_stations_url = props.get('observationStations', '')
                logger.info(f"Weather service initialized for {STATION_NAME}")
        except Exception as e:
            logger.warning(f"Weather service unavailable: {e}")
            self.nws_office = None
    
    def fetch_weather(self):
        """Fetch current weather conditions"""
        if not hasattr(self, 'nws_office') or not self.nws_office:
            return
            
        try:
            headers = {'User-Agent': 'WildfireDetectionSystem fire@guard.systems'}
            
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
                                logger.info(f"Using weather station: {self._station_id}")
                    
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
                                timestamp = datetime.now()
                                self.weather_data['timestamp'].append(timestamp)
                                self.weather_data['temperature'].append(temp_c)
                                self.weather_data['wind_speed'].append(wind_speed_ms * 3.6 if wind_speed_ms else 0)  # Convert m/s to km/h
                                self.weather_data['wind_direction'].append(wind_dir_deg if wind_dir_deg else 0)
                                self.weather_data['humidity'].append(humidity_pct if humidity_pct else 50)
                                
                                logger.info(f"Weather updated: T={temp_c}°C, Wind={wind_speed_ms}m/s, Dir={wind_dir_deg}°")
                                
                except Exception as e:
                    logger.error(f"Station data fetch error: {e}")
                    
        except Exception as e:
            logger.error(f"Weather fetch error: {e}")
    
    def weather_thread(self):
        """Weather data collection thread"""
        # Fetch weather immediately on start
        self.fetch_weather()
        
        while self.running:
            time.sleep(300)  # Update every 5 minutes
            self.fetch_weather()
    
    def find_serial_port(self):
        """Auto-detect Polverine sensor device"""
        patterns = ['/dev/cu.usbmodem*', '/dev/cu.usbserial-*']
        for pattern in patterns:
            ports = glob.glob(pattern)
            if ports:
                return ports[0]
        return None
    
    def connect_serial(self):
        """Connect to Polverine sensor hardware"""
        try:
            port = self.find_serial_port()
            if port:
                self.serial_conn = serial.Serial(port, 115200, timeout=1)
                logger.info(f"Polverine sensor connected: {port}")
                return True
        except Exception as e:
            logger.error(f"Sensor connection failed: {e}")
        return False
    
    def read_serial(self):
        """Read sensor data from Polverine hardware"""
        while self.running:
            try:
                if self.serial_conn and self.serial_conn.in_waiting:
                    line = self.serial_conn.readline().decode('utf-8', errors='ignore').strip()
                    if line.startswith('{'):
                        try:
                            data = json.loads(line)
                            self.data_queue.put(('sensor', data))
                        except json.JSONDecodeError:
                            pass
                time.sleep(0.1)
            except Exception as e:
                logger.error(f"Sensor read error: {e}")
                time.sleep(1)
    
    def process_queue(self):
        """Process incoming sensor data"""
        updates = 0
        
        while not self.data_queue.empty():
            try:
                data_type, data = self.data_queue.get_nowait()
                timestamp = datetime.now()
                
                if data_type == 'sensor':
                    # Store raw data for debug display
                    self.raw_sensor_data.append({
                        'timestamp': timestamp.strftime('%H:%M:%S'),
                        'raw_data': data
                    })
                    
                    topic = data.get('topic', '')
                    sensor_data = data.get('data', {})
                    
                    # Create new row for DataFrame
                    new_row = {'timestamp': timestamp}
                    
                    # Process sensor data based on topic
                    if topic == 'bme690':
                        # BME690 air quality sensor - get ALL values
                        new_row.update({
                            'temperature': float(sensor_data.get('T', 0)),
                            'humidity': float(sensor_data.get('H', 0)),
                            'pressure': float(sensor_data.get('P', 0)),
                            'voc_index': float(sensor_data.get('VOC', 0))
                        })
                        # Fill PM values with previous values or 0
                        if not self.sensor_df.empty:
                            last_row = self.sensor_df.iloc[-1]
                            new_row.update({
                                'pm1': last_row.get('pm1', 0),
                                'pm25': last_row.get('pm25', 0),
                                'pm10': last_row.get('pm10', 0)
                            })
                        else:
                            new_row.update({'pm1': 0, 'pm25': 0, 'pm10': 0})
                        
                    elif topic == 'bmv080':
                        # BMV080 particulate matter sensor - get ALL values
                        new_row.update({
                            'pm1': float(sensor_data.get('PM1', 0)),
                            'pm25': float(sensor_data.get('PM25', 0)),
                            'pm10': float(sensor_data.get('PM10', 0))
                        })
                        # Fill environmental values with previous values or defaults
                        if not self.sensor_df.empty:
                            last_row = self.sensor_df.iloc[-1]
                            new_row.update({
                                'temperature': last_row.get('temperature', 20),
                                'humidity': last_row.get('humidity', 50),
                                'pressure': last_row.get('pressure', 1013),
                                'voc_index': last_row.get('voc_index', 100)
                            })
                        else:
                            new_row.update({
                                'temperature': 20, 'humidity': 50, 'pressure': 1013, 'voc_index': 100
                            })
                    
                    # Always add to DataFrame (with complete data)
                    self.sensor_df = pd.concat([self.sensor_df, pd.DataFrame([new_row])], ignore_index=True)
                    
                    # Keep last 7 days for historical analysis
                    cutoff_time = timestamp - timedelta(days=7)
                    self.sensor_df = self.sensor_df[self.sensor_df['timestamp'] > cutoff_time]
                    
                    # Save to database
                    self.save_to_database(new_row)
                    
                    updates += 1
                    
            except queue.Empty:
                break
            except Exception as e:
                logger.error(f"Queue processing error: {e}")
        
        return updates
    
    def start(self):
        """Start data collection"""
        self.running = True
        
        if self.connect_serial():
            threading.Thread(target=self.read_serial, daemon=True).start()
            logger.info("Polverine sensor monitoring active")
        else:
            logger.warning("No Polverine sensor detected - using simulation mode")
            # Start simulation for demo
            threading.Thread(target=self.simulate_data, daemon=True).start()
        
        return True
    
    def simulate_data(self):
        """Simulate sensor data for demo purposes"""
        base_temp = 25
        base_humidity = 45
        base_pm25 = 10
        
        while self.running:
            # Add some realistic variation
            temp_var = np.random.normal(0, 2)
            humidity_var = np.random.normal(0, 5)
            pm_var = np.random.exponential(5)  # PM can spike randomly
            
            # Simulate BME690 data
            bme690_data = {
                'topic': 'bme690',
                'data': {
                    'T': base_temp + temp_var,
                    'H': max(0, min(100, base_humidity + humidity_var)),
                    'P': np.random.normal(1013, 5),
                    'VOC': np.random.normal(150, 20)
                }
            }
            
            # Simulate BMV080 data  
            bmv080_data = {
                'topic': 'bmv080',
                'data': {
                    'PM1': max(0, base_pm25 * 0.7 + pm_var),
                    'PM25': max(0, base_pm25 + pm_var),
                    'PM10': max(0, base_pm25 * 1.5 + pm_var)
                }
            }
            
            self.data_queue.put(('sensor', bme690_data))
            time.sleep(1)
            self.data_queue.put(('sensor', bmv080_data))
            
            time.sleep(30)  # Update every 30 seconds
    
    def stop(self):
        """Stop data collection"""
        self.running = False
        if self.serial_conn:
            self.serial_conn.close()

# Initialize data handler
data_handler = WildfireDataHandler()

# Create Dash app with Bootstrap theme
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP])
app.title = f"{COMPANY_NAME} - Wildfire Detection System"

# Custom CSS for technical appearance
custom_css = """
    body { 
        font-family: 'Courier New', 'Monaco', 'Menlo', monospace !important;
        background-color: #ffffff !important;
        color: #000000 !important;
    }
    .main-header {
        background: #ffffff;
        border: 2px solid #333333;
        padding: 15px;
        margin-bottom: 15px;
        font-family: 'Courier New', monospace;
    }
    .risk-card {
        border: 2px solid #333333;
        background: #f8f8f8;
        font-family: 'Courier New', monospace;
        box-shadow: none;
    }
    .sensor-card {
        background: #f8f8f8;
        border: 1px solid #666666;
        border-radius: 0px;
        box-shadow: none;
        font-family: 'Courier New', monospace;
    }
    .card-header {
        background: #e9ecef !important;
        border-bottom: 1px solid #666666 !important;
        font-family: 'Courier New', monospace !important;
        font-weight: bold !important;
    }
    .metric-value {
        font-size: 1.8rem;
        font-weight: bold;
        color: #000000;
        font-family: 'Courier New', monospace;
    }
    .raw-data {
        background: #000000;
        color: #00ff00;
        padding: 10px;
        font-family: 'Courier New', monospace;
        font-size: 11px;
        border: 1px solid #333333;
        max-height: 200px;
        overflow-y: auto;
    }
    .debug-section {
        background: #f0f0f0;
        border: 1px solid #999999;
        padding: 10px;
        font-family: 'Courier New', monospace;
        font-size: 12px;
    }
    .risk-critical { border-color: #dc3545 !important; background: #ffe6e6 !important; }
    .risk-high { border-color: #fd7e14 !important; background: #fff3e6 !important; }
    .risk-moderate { border-color: #ffc107 !important; background: #fffbe6 !important; }
    .risk-low { border-color: #20c997 !important; background: #e6fff9 !important; }
    .risk-minimal { border-color: #28a745 !important; background: #e6ffe6 !important; }
    h1, h2, h3, h4, h5, h6 {
        font-family: 'Courier New', monospace !important;
        font-weight: bold !important;
    }
"""

# Embed custom CSS
app.index_string = f'''
<!DOCTYPE html>
<html>
    <head>
        {{%metas%}}
        <title>{{%title%}}</title>
        {{%favicon%}}
        {{%css%}}
        <style>{custom_css}</style>
    </head>
    <body>
        {{%app_entry%}}
        <footer>
            {{%config%}}
            {{%scripts%}}
            {{%renderer%}}
        </footer>
    </body>
</html>
'''

# Main layout
app.layout = dbc.Container([
    dcc.Store(id='data-store'),
    
    # Header
    dbc.Row([
        dbc.Col([
            html.Div([
                html.H1(f"{COMPANY_NAME}", className="mb-1", 
                       style={'color': '#000000', 'fontSize': '2.5rem', 'fontWeight': 'bold'}),
                html.H2("Wildfire Detection & Early Warning System", 
                       style={'color': '#6c757d', 'fontSize': '1.5rem', 'fontWeight': '300'}),
                html.P(f"Station: {STATION_NAME} | GPS: {STATION_LAT:.4f}, {STATION_LON:.4f}",
                       style={'color': '#6c757d', 'fontSize': '0.9rem', 'margin': '0'})
            ], className="main-header")
        ])
    ], className="mb-4"),
    
    
    # Main Dashboard Grid
    dbc.Row([
        # Left Column - Current Readings
        dbc.Col([
            dbc.Card([
                dbc.CardHeader(html.H4("LIVE SENSOR READINGS", className="mb-0")),
                dbc.CardBody(id="current-readings")
            ], className="sensor-card mb-4"),
            
            dbc.Card([
                dbc.CardHeader(html.H4("STATION LOCATION", className="mb-0")),
                dbc.CardBody([
                    dcc.Graph(id="location-map", config={'displayModeBar': False})
                ])
            ], className="sensor-card")
        ], width=4),
        
        # Center Column - Environmental Charts
        dbc.Col([
            dbc.Card([
                dbc.CardHeader(html.H4("ENVIRONMENTAL CONDITIONS", className="mb-0")),
                dbc.CardBody([
                    dcc.Graph(id="environmental-chart", config={'displayModeBar': True})
                ])
            ], className="sensor-card mb-4"),
            
            dbc.Card([
                dbc.CardHeader(html.H4("PARTICULATE MATTER (SMOKE DETECTION)", className="mb-0")),
                dbc.CardBody([
                    dcc.Graph(id="particle-chart", config={'displayModeBar': True})
                ])
            ], className="sensor-card")
        ], width=4),
        
        # Right Column - Risk Analysis
        dbc.Col([
            dbc.Card([
                dbc.CardHeader(html.H4("WILDFIRE RISK ANALYSIS", className="mb-0")),
                dbc.CardBody([
                    dcc.Graph(id="risk-chart", config={'displayModeBar': False})
                ])
            ], className="sensor-card mb-4"),
            
            dbc.Card([
                dbc.CardHeader(html.H4("WEATHER CONDITIONS", className="mb-0")),
                dbc.CardBody(id="weather-display")
            ], className="sensor-card mb-4"),
            
            dbc.Card([
                dbc.CardHeader(html.H4("SYSTEM STATUS", className="mb-0")),
                dbc.CardBody(id="system-status")
            ], className="sensor-card mb-4"),
            
            dbc.Card([
                dbc.CardHeader(html.H4("RAW SENSOR DATA [DEBUG]", className="mb-0")),
                dbc.CardBody([
                    html.Div(id="raw-sensor-debug", className="raw-data")
                ])
            ], className="sensor-card")
        ], width=4)
    ]),
    
    # Auto-refresh interval
    dcc.Interval(id='interval', interval=5000, n_intervals=0)
    
], fluid=True, style={'backgroundColor': '#ffffff', 'minHeight': '100vh', 'padding': '15px'})

# Dashboard Callbacks

@app.callback(Output('data-store', 'data'), Input('interval', 'n_intervals'))
def update_data_store(n):
    """Update central data store"""
    updates = data_handler.process_queue()
    
    # Convert DataFrame to dict for JSON serialization
    sensor_dict = {}
    if not data_handler.sensor_df.empty:
        df = data_handler.sensor_df.copy()
        df['timestamp'] = df['timestamp'].dt.strftime('%Y-%m-%dT%H:%M:%S.%f')
        
        # Fill NaN values with 0 and ensure all columns exist
        for col in ['temperature', 'humidity', 'pressure', 'voc_index', 'pm1', 'pm25', 'pm10']:
            if col not in df.columns:
                df[col] = 0
        df = df.fillna(0)
        sensor_dict = df.to_dict('list')
    
    # Calculate current wildfire risk
    risk_score, risk_level = data_handler.risk_calculator.calculate_wildfire_risk(
        data_handler.sensor_df
    )
    
    # Convert weather data properly for JSON serialization
    weather_dict = {}
    for key, value in data_handler.weather_data.items():
        if key == 'timestamp':
            weather_dict[key] = [t.isoformat() for t in value] if value else []
        elif key in ['conditions', 'station_id']:
            weather_dict[key] = value
        else:
            weather_dict[key] = list(value) if value is not None else []
    
    return {
        'sensor': sensor_dict,
        'weather': weather_dict,
        'risk_score': risk_score,
        'risk_level': risk_level,
        'updates': updates,
        'raw_data': list(data_handler.raw_sensor_data),
        'timestamp': datetime.now().isoformat()
    }

@app.callback(Output('risk-display', 'children'), Input('data-store', 'data'))
def update_risk_display(data):
    """Update wildfire risk display"""
    if not data:
        return html.H2("INITIALIZING...", style={'color': '#6c757d'})
    
    risk_score = data.get('risk_score', 0)
    risk_level = data.get('risk_level', 'UNKNOWN')
    
    # Color coding for risk levels
    colors = {
        'CRITICAL': '#dc3545',
        'HIGH': '#fd7e14', 
        'MODERATE': '#ffc107',
        'LOW': '#20c997',
        'MINIMAL': '#28a745'
    }
    
    color = colors.get(risk_level, '#6c757d')
    
    return [
        html.H1(f"{risk_score}%", style={'color': color, 'fontSize': '4rem', 'margin': '0'}),
        html.H2(risk_level, style={'color': color, 'fontSize': '2rem', 'margin': '10px 0'}),
        html.P(f"Risk Score: {risk_score}/100", style={'color': '#6c757d', 'fontSize': '1.1rem'})
    ]

@app.callback(Output('current-readings', 'children'), Input('data-store', 'data'))
def update_current_readings(data):
    """Display current sensor readings"""
    if not data:
        return html.P("SENSORS CONNECTING...", style={'textAlign': 'center', 'color': '#6c757d'})
    
    # Get latest values directly from raw data if available
    raw_data = data.get('raw_data', [])
    latest_bme690 = None
    latest_bmv080 = None
    
    # Find the most recent readings of each type
    for entry in reversed(raw_data):
        raw_json = entry.get('raw_data', {})
        topic = raw_json.get('topic', '')
        
        if topic == 'bme690' and latest_bme690 is None:
            latest_bme690 = raw_json.get('data', {})
        elif topic == 'bmv080' and latest_bmv080 is None:
            bmv_data = raw_json.get('data', {})
            # Only use BMV080 data if it has non-zero PM values (sensor active)
            if bmv_data.get('PM1', 0) > 0 or bmv_data.get('PM25', 0) > 0 or bmv_data.get('PM10', 0) > 0:
                latest_bmv080 = bmv_data
        
        if latest_bme690:  # Continue until we get BME690 data
            break
    
    # If no valid BMV080 data found with non-zero values, look for the most recent BMV080 reading anyway
    if not latest_bmv080:
        for entry in reversed(raw_data):
            raw_json = entry.get('raw_data', {})
            if raw_json.get('topic') == 'bmv080':
                latest_bmv080 = raw_json.get('data', {})
                break
    
    # If still no BMV080 data and we have processed data, use last known values
    if not latest_bmv080 and data.get('sensor', {}).get('pm25'):
        sensor_data = data['sensor']
        if sensor_data.get('pm25') and len(sensor_data['pm25']) > 0:
            # Find the last non-zero PM reading from processed data
            for i in reversed(range(len(sensor_data['pm25']))):
                if sensor_data['pm25'][i] > 0 or sensor_data['pm1'][i] > 0 or sensor_data['pm10'][i] > 0:
                    latest_bmv080 = {
                        'PM1': sensor_data['pm1'][i],
                        'PM25': sensor_data['pm25'][i], 
                        'PM10': sensor_data['pm10'][i]
                    }
                    break
    
    # Extract values
    latest = {
        'temp': float(latest_bme690.get('T', 0)) if latest_bme690 else 0,
        'humidity': float(latest_bme690.get('H', 0)) if latest_bme690 else 0,
        'pressure': float(latest_bme690.get('P', 0)) if latest_bme690 else 0,
        'voc': float(latest_bme690.get('VOC', 0)) if latest_bme690 else 0,
        'pm1': float(latest_bmv080.get('PM1', 0)) if latest_bmv080 else 0,
        'pm25': float(latest_bmv080.get('PM25', 0)) if latest_bmv080 else 0,
        'pm10': float(latest_bmv080.get('PM10', 0)) if latest_bmv080 else 0
    }
    
    # Status colors based on thresholds
    def get_status_color(param, value):
        if param == 'temp':
            return '#dc3545' if value > 35 else '#28a745'
        elif param == 'pm25':
            if value > 35: return '#dc3545'
            elif value > 15: return '#fd7e14'
            else: return '#28a745'
        elif param == 'voc':
            if value > 200: return '#dc3545'
            elif value > 150: return '#fd7e14'
            else: return '#28a745'
        return '#28a745'
    
    readings = [
        dbc.Row([
            dbc.Col(html.Strong("Temperature"), width=6),
            dbc.Col(html.Span(f"{latest['temp']:.1f}°C", 
                             style={'color': get_status_color('temp', latest['temp'])}), width=6)
        ], className="mb-2"),
        
        dbc.Row([
            dbc.Col(html.Strong("Humidity"), width=6),
            dbc.Col(f"{latest['humidity']:.0f}%", width=6)
        ], className="mb-2"),
        
        dbc.Row([
            dbc.Col(html.Strong("Pressure"), width=6),
            dbc.Col(f"{latest['pressure']:.0f} hPa", width=6)
        ], className="mb-2"),
        
        dbc.Row([
            dbc.Col(html.Strong("VOC Index"), width=6),
            dbc.Col(html.Span(f"{latest['voc']:.0f}", 
                             style={'color': get_status_color('voc', latest['voc'])}), width=6)
        ], className="mb-2"),
        
        html.Hr(),
        html.H6("PARTICULATE MATTER", className="text-muted mb-2"),
        
        dbc.Row([
            dbc.Col(html.Strong("PM1.0"), width=6),
            dbc.Col(f"{latest['pm1']:.1f} μg/m³", width=6)
        ], className="mb-1"),
        
        dbc.Row([
            dbc.Col(html.Strong("PM2.5"), width=6),
            dbc.Col(html.Span(f"{latest['pm25']:.1f} μg/m³", 
                             style={'color': get_status_color('pm25', latest['pm25'])}), width=6)
        ], className="mb-1"),
        
        dbc.Row([
            dbc.Col(html.Strong("PM10"), width=6),
            dbc.Col(f"{latest['pm10']:.1f} μg/m³", width=6)
        ], className="mb-1"),
        
        # BMV080 status indicator
        html.Div([
            html.P(f"BMV080 Status: {'MEASURING' if (latest['pm1'] > 0 or latest['pm25'] > 0 or latest['pm10'] > 0) else 'DUTY CYCLE (60s)'}", 
                   style={'fontSize': '10px', 'color': '#666666', 'margin': '5px 0 0 0', 'fontFamily': 'Courier New, monospace'}),
            html.P("Note: PM sensor saves power between measurements", 
                   style={'fontSize': '9px', 'color': '#999999', 'margin': '2px 0 0 0', 'fontFamily': 'Courier New, monospace'})
        ])
    ]
    
    return readings

@app.callback(Output('location-map', 'figure'), Input('data-store', 'data'))
def update_location_map(data):
    """Display station location with risk indicator"""
    risk_score = data.get('risk_score', 0) if data else 0
    
    # Color based on risk level
    if risk_score >= 80:
        color = '#dc3545'
    elif risk_score >= 60:
        color = '#fd7e14'
    elif risk_score >= 40:
        color = '#ffc107'
    elif risk_score >= 20:
        color = '#20c997'
    else:
        color = '#28a745'
    
    fig = go.Figure()
    
    fig.add_trace(go.Scattermapbox(
        lat=[STATION_LAT],
        lon=[STATION_LON],
        mode='markers',
        marker=dict(
            size=20,
            color=color,
            opacity=0.8
        ),
        text=[f"{STATION_NAME}<br>Risk: {risk_score}%"],
        hoverinfo='text'
    ))
    
    fig.update_layout(
        mapbox=dict(
            style="carto-darkmatter",  # Dark theme for technical look
            center=dict(lat=STATION_LAT, lon=STATION_LON),
            zoom=10
        ),
        height=300,
        margin=dict(l=0, r=0, t=0, b=0),
        paper_bgcolor='#f8f8f8',
        font=dict(family='Courier New, monospace')
    )
    
    return fig

@app.callback(Output('environmental-chart', 'figure'), Input('data-store', 'data'))
def update_environmental_chart(data):
    """Environmental conditions chart with historical data and time navigation"""
    # Use historical data from data handler
    df = data_handler.sensor_df
    
    if df.empty:
        fig = go.Figure()
        fig.add_annotation(
            text="Loading historical data...",
            xref="paper", yref="paper",
            x=0.5, y=0.5, showarrow=False,
            font=dict(size=16, color="#6c757d")
        )
        fig.update_layout(height=400, paper_bgcolor='white')
        return fig
    
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=['Temperature (°C)', 'Humidity (%)', 'Pressure (hPa)', 'VOC Index'],
        vertical_spacing=0.12,
        horizontal_spacing=0.1
    )
    
    # Temperature
    if 'temperature' in df.columns:
        fig.add_trace(go.Scatter(
            x=df['timestamp'], y=df['temperature'],
            line=dict(color='#dc3545', width=2),
            name='Temperature',
            hovertemplate='%{y:.1f}°C<extra></extra>'
        ), row=1, col=1)
    
    # Humidity
    if 'humidity' in df.columns:
        fig.add_trace(go.Scatter(
            x=df['timestamp'], y=df['humidity'],
            line=dict(color='#007bff', width=2),
            name='Humidity',
            hovertemplate='%{y:.0f}%<extra></extra>'
        ), row=1, col=2)
    
    # Pressure
    if 'pressure' in df.columns:
        fig.add_trace(go.Scatter(
            x=df['timestamp'], y=df['pressure'],
            line=dict(color='#28a745', width=2),
            name='Pressure',
            hovertemplate='%{y:.1f} hPa<extra></extra>'
        ), row=2, col=1)
    
    # VOC Index
    if 'voc_index' in df.columns:
        fig.add_trace(go.Scatter(
            x=df['timestamp'], y=df['voc_index'],
            line=dict(color='#fd7e14', width=2),
            name='VOC',
            hovertemplate='VOC: %{y:.0f}<extra></extra>'
        ), row=2, col=2)
    
    # Add time navigation controls
    fig.update_layout(
        height=500,  # Increased height for controls
        paper_bgcolor='#f8f8f8',
        plot_bgcolor='#ffffff',
        font=dict(color='#000000', size=10, family='Courier New, monospace'),
        showlegend=False,
        hovermode='x unified',
        xaxis=dict(
            rangeslider=dict(visible=True, thickness=0.05),
            rangeselector=dict(
                buttons=list([
                    dict(count=1, label="1h", step="hour", stepmode="backward"),
                    dict(count=6, label="6h", step="hour", stepmode="backward"),
                    dict(count=24, label="24h", step="hour", stepmode="backward"),
                    dict(count=3, label="3d", step="day", stepmode="backward"),
                    dict(count=7, label="7d", step="day", stepmode="backward"),
                    dict(step="all", label="All")
                ]),
                x=0.01,
                y=1.02,
                bgcolor='#f8f9fa',
                bordercolor='#dee2e6',
                borderwidth=1
            ),
            type='date'
        )
    )
    
    # Update all subplot x-axes
    for i in range(1, 3):
        for j in range(1, 3):
            fig.update_xaxes(
                showgrid=True, gridcolor='#cccccc', linecolor='#666666',
                type='date', row=i, col=j
            )
            fig.update_yaxes(
                showgrid=True, gridcolor='#cccccc', linecolor='#666666',
                row=i, col=j
            )
    
    return fig

@app.callback(Output('particle-chart', 'figure'), Input('data-store', 'data'))
def update_particle_chart(data):
    """Particulate matter chart with historical data and time navigation"""
    # Use historical data from data handler
    df = data_handler.sensor_df
    
    if df.empty:
        return go.Figure()
    
    fig = go.Figure()
    
    # Add PM traces with historical data
    pm_columns = [
        ('pm1', '#007bff', 'PM1.0'),
        ('pm25', '#dc3545', 'PM2.5'),
        ('pm10', '#28a745', 'PM10')
    ]
    
    for col, color, name in pm_columns:
        if col in df.columns:
            fig.add_trace(go.Scatter(
                x=df['timestamp'], y=df[col],
                name=name,
                line=dict(color=color, width=2),
                mode='lines+markers',
                marker=dict(size=4),
                hovertemplate=f'{name}: %{{y:.1f}} μg/m³<extra></extra>'
            ))
    
    # Add WHO guidelines
    fig.add_hline(y=15, line_dash="dash", line_color="orange", 
                  annotation_text="WHO 24h Guideline (PM2.5)")
    fig.add_hline(y=35, line_dash="dash", line_color="red", 
                  annotation_text="Unhealthy Level")
    
    # Add time navigation controls
    fig.update_layout(
        height=500,  # Increased height for controls
        paper_bgcolor='#f8f8f8',
        plot_bgcolor='#ffffff',
        yaxis_title="Concentration (μg/m³)",
        font=dict(color='#000000', family='Courier New, monospace'),
        legend=dict(x=0.02, y=0.98),
        hovermode='x unified',
        xaxis=dict(
            rangeslider=dict(visible=True, thickness=0.1),
            rangeselector=dict(
                buttons=list([
                    dict(count=1, label="1h", step="hour", stepmode="backward"),
                    dict(count=6, label="6h", step="hour", stepmode="backward"),
                    dict(count=24, label="24h", step="hour", stepmode="backward"),
                    dict(count=3, label="3d", step="day", stepmode="backward"),
                    dict(count=7, label="7d", step="day", stepmode="backward"),
                    dict(step="all", label="All")
                ]),
                x=0.01, y=1.02,
                bgcolor='#f8f9fa',
                bordercolor='#dee2e6',
                borderwidth=1
            ),
            type='date'
        )
    )
    
    fig.update_xaxes(showgrid=True, gridcolor='#cccccc', linecolor='#666666', type='date')
    fig.update_yaxes(showgrid=True, gridcolor='#cccccc', linecolor='#666666')
    
    return fig

@app.callback(Output('risk-chart', 'figure'), Input('data-store', 'data'))
def update_risk_chart(data):
    """Wildfire risk analysis chart"""
    if not data or not data.get('sensor', {}).get('timestamp'):
        return go.Figure()
    
    sensor = data['sensor']
    timestamps_raw = sensor.get('timestamp', [])
    
    if not timestamps_raw:
        return go.Figure()
    
    try:
        timestamps = [datetime.fromisoformat(t) for t in timestamps_raw[-50:]]
    except (ValueError, TypeError):
        return go.Figure()
    
    # Calculate risk scores over time
    risk_scores = []
    for i in range(len(timestamps)):
        # Create temporary DataFrame for this point in time
        temp_data = {
            'temperature': sensor['temperature'][i] if i < len(sensor.get('temperature', [])) else 25,
            'humidity': sensor['humidity'][i] if i < len(sensor.get('humidity', [])) else 50,
            'pm1': sensor['pm1'][i] if i < len(sensor.get('pm1', [])) else 0,
            'pm25': sensor['pm25'][i] if i < len(sensor.get('pm25', [])) else 0,
            'pm10': sensor['pm10'][i] if i < len(sensor.get('pm10', [])) else 0,
            'voc_index': sensor['voc_index'][i] if i < len(sensor.get('voc_index', [])) else 100
        }
        
        temp_df = pd.DataFrame([temp_data])
        risk_score, _ = data_handler.risk_calculator.calculate_wildfire_risk(temp_df)
        risk_scores.append(risk_score)
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=timestamps, 
        y=risk_scores,
        mode='lines+markers',
        line=dict(color='#dc3545', width=3),
        marker=dict(size=6),
        name='Wildfire Risk',
        hovertemplate='Risk: %{y:.1f}%<extra></extra>',
        fill='tonexty',
        fillcolor='rgba(220, 53, 69, 0.1)'
    ))
    
    # Add risk level zones
    fig.add_hline(y=80, line_dash="dash", line_color="darkred", 
                  annotation_text="CRITICAL")
    fig.add_hline(y=60, line_dash="dash", line_color="orange", 
                  annotation_text="HIGH")
    fig.add_hline(y=40, line_dash="dash", line_color="gold", 
                  annotation_text="MODERATE")
    fig.add_hline(y=20, line_dash="dash", line_color="teal", 
                  annotation_text="LOW")
    
    fig.update_layout(
        height=400,
        paper_bgcolor='#f8f8f8',
        plot_bgcolor='#ffffff',
        yaxis_title="Risk Score (%)",
        yaxis=dict(range=[0, 100]),
        font=dict(color='#000000', family='Courier New, monospace'),
        showlegend=False
    )
    
    fig.update_xaxes(showgrid=True, gridcolor='#cccccc', linecolor='#666666')
    fig.update_yaxes(showgrid=True, gridcolor='#cccccc', linecolor='#666666')
    
    return fig

@app.callback(Output('system-status', 'children'), Input('data-store', 'data'))
def update_system_status(data):
    """System status information"""
    if not data:
        return html.P("System initializing...", style={'color': '#6c757d'})
    
    sensor_count = len(data['sensor'].get('timestamp', []))
    last_update = data.get('timestamp', '')[:19]
    uptime = datetime.now() - data_handler.start_time
    
    status_items = [
        dbc.Row([
            dbc.Col("Sensor Readings:", width=6),
            dbc.Col(f"{sensor_count}", width=6, style={'textAlign': 'right'})
        ], className="mb-2"),
        
        dbc.Row([
            dbc.Col("System Uptime:", width=6),
            dbc.Col(f"{str(uptime).split('.')[0]}", width=6, style={'textAlign': 'right'})
        ], className="mb-2"),
        
        dbc.Row([
            dbc.Col("Last Update:", width=6),
            dbc.Col(f"{last_update.split('T')[1] if 'T' in last_update else last_update}", 
                   width=6, style={'textAlign': 'right'})
        ], className="mb-2"),
        
        html.Hr(),
        
        dbc.Alert([
            html.H6("🔥 WILDFIRE MONITORING ACTIVE", className="mb-0"),
            html.P("Real-time environmental analysis", className="mb-0", style={'fontSize': '0.9rem'})
        ], color="success" if sensor_count > 5 else "warning", className="mt-3")
    ]
    
    return status_items

@app.callback(Output('weather-display', 'children'), Input('data-store', 'data'))
def update_weather_display(data):
    """Display weather conditions including wind data"""
    if not data:
        return html.P("Loading weather data...", style={'color': '#666666'})
    
    weather = data.get('weather', {})
    conditions = weather.get('conditions', 'No current conditions available')
    station_id = weather.get('station_id', 'Unknown')
    
    # Get latest weather readings
    latest_weather = {}
    if weather.get('temperature') and len(weather['temperature']) > 0:
        latest_weather = {
            'temp': weather['temperature'][-1],
            'wind_speed': weather.get('wind_speed', [0])[-1] if weather.get('wind_speed') else 0,
            'wind_dir': weather.get('wind_direction', [0])[-1] if weather.get('wind_direction') else 0,
            'humidity': weather.get('humidity', [50])[-1] if weather.get('humidity') else 50
        }
    
    # Convert wind direction to compass
    def degrees_to_compass(degrees):
        if degrees is None or degrees < 0:
            return "VAR"
        directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
                      "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
        index = round(degrees / 22.5) % 16
        return directions[index]
    
    if latest_weather:
        weather_display = [
            dbc.Row([
                dbc.Col(html.Strong("Station ID:"), width=6),
                dbc.Col(station_id, width=6)
            ], className="mb-2"),
            
            dbc.Row([
                dbc.Col(html.Strong("Temperature:"), width=6),
                dbc.Col(f"{latest_weather['temp']:.1f}°C", width=6)
            ], className="mb-2"),
            
            dbc.Row([
                dbc.Col(html.Strong("Wind Speed:"), width=6),
                dbc.Col(f"{latest_weather['wind_speed']:.1f} km/h", width=6)
            ], className="mb-2"),
            
            dbc.Row([
                dbc.Col(html.Strong("Wind Direction:"), width=6),
                dbc.Col(f"{latest_weather['wind_dir']:.0f}° ({degrees_to_compass(latest_weather['wind_dir'])})", width=6)
            ], className="mb-2"),
            
            dbc.Row([
                dbc.Col(html.Strong("Ext. Humidity:"), width=6),
                dbc.Col(f"{latest_weather['humidity']:.0f}%", width=6)
            ], className="mb-2"),
            
            html.Hr(),
            html.P(conditions, style={
                'fontSize': '11px',
                'color': '#666666',
                'marginTop': '10px',
                'lineHeight': '1.4',
                'fontFamily': 'Courier New, monospace'
            })
        ]
    else:
        weather_display = [
            html.P("Fetching weather data...", style={'color': '#666666'}),
            html.P(f"Station: {station_id}", style={'fontSize': '11px', 'color': '#999999'})
        ]
    
    return weather_display

@app.callback(Output('raw-sensor-debug', 'children'), Input('data-store', 'data'))
def update_raw_sensor_debug(data):
    """Display raw sensor data for debugging"""
    if not data or not data.get('raw_data'):
        return "WAITING FOR SENSOR DATA..."
    
    raw_data = data['raw_data']
    
    # Display last 10 sensor readings
    debug_lines = []
    for entry in raw_data[-10:]:
        timestamp = entry['timestamp']
        raw_json = entry['raw_data']
        
        # Format the JSON nicely
        topic = raw_json.get('topic', 'unknown')
        sensor_data = raw_json.get('data', {})
        
        if topic == 'bme690':
            line = f"[{timestamp}] BME690 | T:{sensor_data.get('T', 0):.1f}°C H:{sensor_data.get('H', 0):.1f}% P:{sensor_data.get('P', 0):.1f}hPa VOC:{sensor_data.get('VOC', 0):.1f}"
        elif topic == 'bmv080':
            pm_status = "ACTIVE" if (sensor_data.get('PM1', 0) > 0 or sensor_data.get('PM25', 0) > 0 or sensor_data.get('PM10', 0) > 0) else "DUTY"
            line = f"[{timestamp}] BMV080 | PM1:{sensor_data.get('PM1', 0):.0f} PM2.5:{sensor_data.get('PM25', 0):.0f} PM10:{sensor_data.get('PM10', 0):.0f} μg/m³ [{pm_status}]"
        else:
            line = f"[{timestamp}] {topic} | {sensor_data}"
        
        debug_lines.append(line)
    
    debug_text = "\n".join(debug_lines)
    
    return html.Pre(debug_text, style={
        'margin': '0',
        'whiteSpace': 'pre-wrap',
        'fontSize': '11px',
        'lineHeight': '1.2'
    })

if __name__ == '__main__':
    logger.info(f"{COMPANY_NAME} - Wildfire Detection Dashboard Starting...")
    logger.info(f"Station: {STATION_NAME}")
    logger.info(f"Location: {STATION_LAT:.6f}, {STATION_LON:.6f}")
    
    if not data_handler.start():
        logger.error("CRITICAL ERROR: Unable to initialize system.")
        exit(1)
    
    try:
        logger.info("Dashboard available at: http://localhost:8090")
        app.run(debug=False, host='0.0.0.0', port=8090)
    except KeyboardInterrupt:
        logger.info("Shutting down dashboard...")
    finally:
        data_handler.stop()
        logger.info("Dashboard stopped")