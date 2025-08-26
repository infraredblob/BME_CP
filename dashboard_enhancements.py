#!/usr/bin/env python3
"""
Dashboard Enhancements - Add historical data loading and time navigation
"""

# Add this code to your dashboard after line 225 (after save_to_database method)

def load_historical_data(self, hours_back=24):
    """Load historical data from database"""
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
        
        df = pd.read_sql_query(query, conn, params=(start_time.isoformat(),))
        conn.close()
        
        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            logger.info(f"Loaded {len(df)} historical records from database")
            return df
        else:
            logger.info("No historical data found")
            return pd.DataFrame()
            
    except Exception as e:
        logger.error(f"Error loading historical data: {e}")
        return pd.DataFrame()

# Enhanced chart update functions with time navigation
def create_chart_with_time_nav(df, title, y_columns, colors=None, height=400):
    """Create chart with time navigation controls"""
    if df.empty:
        fig = go.Figure()
        fig.add_annotation(
            text="No historical data available",
            x=0.5, y=0.5, showarrow=False,
            font=dict(size=16, color="#6c757d")
        )
        fig.update_layout(height=height, paper_bgcolor='white')
        return fig
    
    fig = go.Figure()
    
    # Add traces for each column
    colors = colors or ['#007bff', '#28a745', '#dc3545', '#ffc107']
    for i, col in enumerate(y_columns):
        if col in df.columns:
            fig.add_trace(go.Scatter(
                x=df['timestamp'],
                y=df[col],
                mode='lines+markers',
                name=col.replace('_', ' ').title(),
                line=dict(color=colors[i % len(colors)], width=2),
                marker=dict(size=4),
                hovertemplate=f'{col}: %{{y:.1f}}<br>Time: %{{x}}<extra></extra>'
            ))
    
    # Add range selector buttons
    fig.update_layout(
        title=dict(text=title, x=0.5, font=dict(size=16, color='#2c3e50')),
        height=height,
        paper_bgcolor='#f8f8f8',
        plot_bgcolor='#ffffff',
        hovermode='x unified',
        xaxis=dict(
            title="Time",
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
        ),
        yaxis=dict(title="Value"),
        margin=dict(l=50, r=50, t=60, b=100),
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.3,
            xanchor="center",
            x=0.5
        )
    )
    
    return fig