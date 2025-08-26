#!/usr/bin/env python3
"""
Wildfire Dashboard Launcher - Handles port conflicts automatically
"""

import socket
import sys
import os
import subprocess

def is_port_available(port):
    """Check if a port is available"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(('127.0.0.1', port))
            return True
        except OSError:
            return False

def find_available_port(start_port=8090, max_attempts=20):
    """Find an available port starting from start_port"""
    for port in range(start_port, start_port + max_attempts):
        if is_port_available(port):
            return port
    return None

def update_dashboard_port(port):
    """Update the dashboard file with the new port"""
    dashboard_file = 'wildfire_detection_dashboard.py'
    
    # Read the file
    with open(dashboard_file, 'r') as f:
        content = f.read()
    
    # Replace the port
    import re
    content = re.sub(
        r'app\.run\(debug=False, host=\'0\.0\.0\.0\', port=\d+\)',
        f'app.run(debug=False, host=\'0.0.0.0\', port={port})',
        content
    )
    
    content = re.sub(
        r'logger\.info\("Dashboard available at: http://localhost:\d+"\)',
        f'logger.info("Dashboard available at: http://localhost:{port}")',
        content
    )
    
    # Write back
    with open(dashboard_file, 'w') as f:
        f.write(content)
    
    return port

def main():
    print("🔥 Starting Wildfire Detection Dashboard...")
    
    # Find available port
    port = find_available_port()
    if not port:
        print("❌ Error: No available ports found!")
        sys.exit(1)
    
    print(f"✅ Found available port: {port}")
    
    # Update dashboard with the port
    update_dashboard_port(port)
    print(f"✅ Updated dashboard to use port {port}")
    
    # Start the dashboard
    print(f"🚀 Starting dashboard at http://localhost:{port}")
    print("Press Ctrl+C to stop")
    print("-" * 50)
    
    try:
        # Run the dashboard
        subprocess.run([sys.executable, 'wildfire_detection_dashboard.py'], check=True)
    except KeyboardInterrupt:
        print("\n🛑 Dashboard stopped by user")
    except Exception as e:
        print(f"❌ Error starting dashboard: {e}")

if __name__ == '__main__':
    main()