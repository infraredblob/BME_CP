#!/usr/bin/env python3
"""
Enhanced Wildfire Detection Dashboard with Historical Data & Time Navigation
"""

import dash
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc
import plotly.graph_objs as go
from plotly.subplots import make_subplots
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
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class EnhancedDataHandler:
    """Enhanced data handler with historical data support"""
    
    def __init__(self):
        self.sensor_df = pd.DataFrame()
        self.serial_conn = None
        self.data_queue = queue.Queue()
        
        # Initialize database
        self.init_database()
        
        # Load historical data on startup
        self.load_historical_data()
        
        # Connect to sensor
        self.connect_sensor()
        
        # Start data collection
        threading.Thread(target=self.data_collection_thread, daemon=True).start()
    
    def init_database(self):
        """Initialize SQLite database"""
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
            logger.info("Database initialized")
        except Exception as e:
            logger.error(f"Database init error: {e}")
    
    def load_historical_data(self, hours_back=168):  # 7 days
        """Load historical data from database"""
        try:
            conn = sqlite3.connect('data/wildfire_data.db')
            
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=hours_back)
            
            query = '''
                SELECT timestamp, temperature, humidity, pressure, voc_index, 
                       pm1, pm25, pm10, wildfire_risk, risk_level
                FROM sensor_readings 
                WHERE timestamp >= ? 
                ORDER BY timestamp
            '''
            
            df = pd.read_sql_query(query, conn, params=(start_time.isoformat(),))
            conn.close()
            
            if not df.empty:
                df['timestamp'] = pd.to_datetime(df['timestamp'])
                self.sensor_df = df
                logger.info(f"Loaded {len(df)} historical records")
            else:
                logger.info("No historical data found")
                
        except Exception as e:
            logger.error(f"Error loading historical data: {e}")
    
    def connect_sensor(self):
        """Connect to Polverine sensor"""
        try:
            patterns = ['/dev/cu.usbmodem*', '/dev/cu.usbserial-*']
            for pattern in patterns:
                ports = glob.glob(pattern)
                if ports:
                    self.serial_conn = serial.Serial(ports[0], 115200, timeout=1)
                    logger.info(f"Connected to sensor: {ports[0]}")
                    return True
        except Exception as e:
            logger.error(f"Sensor connection error: {e}")
        return False
    
    def save_to_database(self, data):
        """Save data to database"""
        try:
            conn = sqlite3.connect('data/wildfire_data.db')
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO sensor_readings 
                (timestamp, temperature, humidity, pressure, voc_index, pm1, pm25, pm10, wildfire_risk, risk_level)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                data['timestamp'].isoformat(),
                data.get('temperature', 0),
                data.get('humidity', 0),
                data.get('pressure', 0),
                data.get('voc_index', 0),
                data.get('pm1', 0),
                data.get('pm25', 0),
                data.get('pm10', 0),
                data.get('wildfire_risk', 0),
                data.get('risk_level', 'LOW')
            ))
            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Database save error: {e}")
    
    def data_collection_thread(self):
        """Background thread for sensor data collection"""
        while True:
            if self.serial_conn and self.serial_conn.in_waiting > 0:
                try:
                    line = self.serial_conn.readline().decode('utf-8', errors='ignore').strip()
                    if line.startswith('{'):
                        data = json.loads(line)
                        timestamp = datetime.now()
                        
                        # Process BMV080 (particulate matter)
                        if data.get('topic') == 'bmv080':
                            sensor_data = data.get('data', {})
                            new_data = {
                                'timestamp': timestamp,
                                'pm1': float(sensor_data.get('PM1', 0)),
                                'pm25': float(sensor_data.get('PM25', 0)),
                                'pm10': float(sensor_data.get('PM10', 0))
                            }
                            self.update_dataframe(new_data)
                        
                        # Process BME690 (environmental)
                        elif data.get('topic') == 'bme690':
                            sensor_data = data.get('data', {})
                            new_data = {
                                'timestamp': timestamp,
                                'temperature': float(sensor_data.get('T', 0)),
                                'humidity': float(sensor_data.get('H', 0)),
                                'pressure': float(sensor_data.get('P', 0)),
                                'voc_index': float(sensor_data.get('VOC', 0))
                            }
                            self.update_dataframe(new_data)
                            
                except Exception as e:
                    logger.error(f"Data processing error: {e}")
            
            time.sleep(0.01)
    
    def update_dataframe(self, new_data):
        """Update the sensor dataframe with new data"""
        try:
            # Add to dataframe
            new_row = pd.DataFrame([new_data])
            self.sensor_df = pd.concat([self.sensor_df, new_row], ignore_index=True)
            
            # Remove duplicates and sort
            self.sensor_df = self.sensor_df.drop_duplicates(subset=['timestamp']).sort_values('timestamp')
            
            # Keep last 7 days
            cutoff = datetime.now() - timedelta(days=7)
            self.sensor_df = self.sensor_df[self.sensor_df['timestamp'] >= cutoff]
            
            # Save to database
            self.save_to_database(new_data)
            
        except Exception as e:
            logger.error(f"DataFrame update error: {e}")

# Initialize data handler
data_handler = EnhancedDataHandler()

# Create Dash app
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP])

# Layout
app.layout = dbc.Container([
    dbc.Row([
        dbc.Col([
            html.H1("🔥 Wildfire Detection Dashboard", className="text-center mb-4"),
            html.P(f"Station: {STATION_NAME}", className="text-center text-muted")
        ])
    ]),
    
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Environmental Conditions", className="card-title"),
                    dcc.Graph(id='environmental-chart')
                ])
            ])
        ], width=6),
        
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Particulate Matter", className="card-title"),
                    dcc.Graph(id='particle-chart')
                ])
            ])
        ], width=6)
    ], className="mb-4"),
    
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Wildfire Risk Analysis", className="card-title"),
                    dcc.Graph(id='risk-chart')
                ])
            ])
        ])
    ]),
    
    dcc.Interval(id='interval', interval=2000, n_intervals=0),
    dcc.Store(id='data-store')
])

@app.callback(
    Output('data-store', 'data'),
    Input('interval', 'n_intervals')
)
def update_data_store(n):
    """Update data store with latest sensor readings"""
    if data_handler.sensor_df.empty:
        return {}
    
    latest = data_handler.sensor_df.iloc[-1]
    return {
        'timestamp': latest.get('timestamp', datetime.now()).isoformat(),
        'temperature': latest.get('temperature', 0),
        'humidity': latest.get('humidity', 0),
        'pressure': latest.get('pressure', 0),
        'voc_index': latest.get('voc_index', 0),
        'pm1': latest.get('pm1', 0),
        'pm25': latest.get('pm25', 0),
        'pm10': latest.get('pm10', 0)
    }

@app.callback(
    Output('environmental-chart', 'figure'),
    Input('data-store', 'data')
)
def update_environmental_chart(data):
    """Environmental chart with time navigation"""
    df = data_handler.sensor_df
    
    if df.empty:
        fig = go.Figure()
        fig.add_annotation(text="Loading historical data...", x=0.5, y=0.5, showarrow=False)
        return fig
    
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=['Temperature (°C)', 'Humidity (%)', 'Pressure (hPa)', 'VOC Index'],
        vertical_spacing=0.15
    )
    
    # Temperature
    if 'temperature' in df.columns:
        fig.add_trace(go.Scatter(
            x=df['timestamp'], y=df['temperature'],
            line=dict(color='#dc3545', width=2),
            name='Temperature'
        ), row=1, col=1)
    
    # Humidity
    if 'humidity' in df.columns:
        fig.add_trace(go.Scatter(
            x=df['timestamp'], y=df['humidity'],
            line=dict(color='#007bff', width=2),
            name='Humidity'
        ), row=1, col=2)
    
    # Pressure
    if 'pressure' in df.columns:
        fig.add_trace(go.Scatter(
            x=df['timestamp'], y=df['pressure'],
            line=dict(color='#28a745', width=2),
            name='Pressure'
        ), row=2, col=1)
    
    # VOC
    if 'voc_index' in df.columns:
        fig.add_trace(go.Scatter(
            x=df['timestamp'], y=df['voc_index'],
            line=dict(color='#ffc107', width=2),
            name='VOC'
        ), row=2, col=2)
    
    # Add range selector and slider
    fig.update_layout(
        height=500,
        showlegend=False,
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
                x=0.01, y=1.15
            ),
            type='date'
        )
    )
    
    return fig

@app.callback(
    Output('particle-chart', 'figure'),
    Input('data-store', 'data')
)
def update_particle_chart(data):
    """Particle chart with time navigation"""
    df = data_handler.sensor_df
    
    if df.empty:
        return go.Figure()
    
    fig = go.Figure()
    
    # Add PM traces
    for pm_col, color, name in [
        ('pm1', '#28a745', 'PM1.0'),
        ('pm25', '#ffc107', 'PM2.5'), 
        ('pm10', '#dc3545', 'PM10')
    ]:
        if pm_col in df.columns:
            fig.add_trace(go.Scatter(
                x=df['timestamp'], y=df[pm_col],
                mode='lines+markers',
                name=name,
                line=dict(color=color, width=2),
                marker=dict(size=4)
            ))
    
    # Add range controls
    fig.update_layout(
        title="Particulate Matter Concentrations",
        height=400,
        yaxis_title="µg/m³",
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
                x=0.01, y=1.02
            ),
            type='date'
        )
    )
    
    return fig

@app.callback(
    Output('risk-chart', 'figure'),
    Input('data-store', 'data')
)
def update_risk_chart(data):
    """Risk analysis with time navigation"""
    df = data_handler.sensor_df
    
    if df.empty:
        return go.Figure()
    
    # Calculate simple risk score
    risk_scores = []
    for _, row in df.iterrows():
        temp_score = min(row.get('temperature', 20) / 40 * 100, 100)
        pm_score = min((row.get('pm25', 0) / 50) * 100, 100)
        voc_score = min(row.get('voc_index', 100) / 500 * 100, 100)
        risk_score = (temp_score * 0.3 + pm_score * 0.5 + voc_score * 0.2)
        risk_scores.append(risk_score)
    
    df['risk_score'] = risk_scores
    
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df['timestamp'], y=df['risk_score'],
        mode='lines+markers',
        name='Risk Score',
        line=dict(color='#dc3545', width=3),
        fill='tozeroy',
        fillcolor='rgba(220, 53, 69, 0.2)'
    ))
    
    fig.update_layout(
        title="Wildfire Risk Score",
        height=400,
        yaxis_title="Risk %",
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
                x=0.01, y=1.02
            ),
            type='date'
        )
    )
    
    return fig

if __name__ == '__main__':
    logger.info("Enhanced Dashboard Starting...")
    logger.info("Dashboard available at: http://localhost:8091")
    app.run_server(debug=False, host='0.0.0.0', port=8091)