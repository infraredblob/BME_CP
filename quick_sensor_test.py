#!/usr/bin/env python3
"""
Quick Polverine sensor test to demonstrate both sensors working
"""

import serial
import serial.tools.list_ports
import time
import json
from datetime import datetime

def find_polverine():
    """Find Polverine USB port"""
    ports = serial.tools.list_ports.comports()
    for port in ports:
        if "usbmodem" in port.device:
            return port.device
    return None

def main():
    port = find_polverine()
    if not port:
        print("❌ Polverine not found!")
        return
    
    print(f"🔬 Polverine Demo - Real Sensor Data Test")
    print(f"📡 Device: {port}")
    print("=" * 60)
    print("⏳ Reading sensor data for 30 seconds...")
    print("   (BMV080 Particulate Matter & BME690 Air Quality)")
    print()
    
    try:
        with serial.Serial(port, 115200, timeout=1) as ser:
            start_time = time.time()
            bmv080_count = 0
            bme690_count = 0
            
            while time.time() - start_time < 30:  # Run for 30 seconds
                if ser.in_waiting > 0:
                    try:
                        line = ser.readline().decode('utf-8', errors='ignore').strip()
                        
                        if line and line.startswith('{'):
                            data = json.loads(line)
                            topic = data.get('topic', 'unknown')
                            timestamp = datetime.now().strftime("%H:%M:%S")
                            
                            if topic == 'bmv080':
                                bmv080_count += 1
                                d = data['data']
                                print(f"🌬️  BMV080 #{bmv080_count} [{timestamp}]")
                                print(f"   PM1.0: {d['PM1']:.0f} µg/m³  PM2.5: {d['PM25']:.0f} µg/m³  PM10: {d['PM10']:.0f} µg/m³")
                                print(f"   Temperature: {d['T']:.1f}°C  Status: {'⚠️ Issues' if d.get('obst')=='yes' or d.get('omr')=='yes' else '✅ Normal'}")
                                print()
                                
                            elif topic == 'bme690':
                                bme690_count += 1
                                d = data['data']
                                print(f"🌡️  BME690 #{bme690_count} [{timestamp}]")
                                print(f"   Temp: {d['T']:.1f}°C  Humidity: {d['H']:.1f}%  Pressure: {d['P']:.1f} hPa")
                                print(f"   IAQ: {d['IAQ']:.0f}  CO2: {d['CO2']:.0f} ppm  VOC: {d['VOC']:.2f} ppm")
                                print()
                                
                    except (json.JSONDecodeError, KeyError):
                        pass
                        
                time.sleep(0.01)
                
    except Exception as e:
        print(f"❌ Error: {e}")
        return
    
    print("=" * 60)
    print(f"📊 Test Results:")
    print(f"   BMV080 Particulate Matter readings: {bmv080_count}")
    print(f"   BME690 Air Quality readings: {bme690_count}")
    
    if bmv080_count > 0 and bme690_count > 0:
        print("✅ SUCCESS: Both sensors are working and providing real data!")
    elif bmv080_count > 0:
        print("⚠️  PARTIAL: BMV080 working, BME690 may need more time")
    elif bme690_count > 0:
        print("⚠️  PARTIAL: BME690 working, BMV080 may need more time") 
    else:
        print("⏳ No sensor data yet - sensors may be in duty cycle")
        print("   (Normal for first boot - try running longer)")

if __name__ == "__main__":
    main()