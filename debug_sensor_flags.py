#!/usr/bin/env python3
"""
Debug BMV080 sensor flags to understand obstruction/range issues
"""

import serial
import time
import json
from datetime import datetime

def main():
    print("🔍 BMV080 Debug - Checking sensor flags")
    print("📡 Device: /dev/cu.usbmodem2101")
    print("=" * 50)
    
    try:
        with serial.Serial('/dev/cu.usbmodem2101', 115200, timeout=1) as ser:
            print("⏳ Monitoring for 20 seconds...")
            print("   Looking for obstruction and range flags...")
            print()
            
            start_time = time.time()
            reading_count = 0
            
            while time.time() - start_time < 20:
                if ser.in_waiting > 0:
                    line = ser.readline().decode('utf-8', errors='ignore').strip()
                    
                    if line and line.startswith('{'):
                        try:
                            data = json.loads(line)
                            if data.get('topic') == 'bmv080':
                                reading_count += 1
                                d = data['data']
                                timestamp = datetime.now().strftime("%H:%M:%S")
                                
                                print(f"📊 BMV080 Reading #{reading_count} [{timestamp}]")
                                print(f"   PM Values: PM1={d['PM1']:.0f}, PM2.5={d['PM25']:.0f}, PM10={d['PM10']:.0f} µg/m³")
                                print(f"   🚨 Obstructed: {d['obst']}")
                                print(f"   📏 Out of range: {d['omr']}")
                                print(f"   🌡️  Temperature: {d['T']:.1f}°C")
                                print()
                                
                                if d['obst'] == 'yes':
                                    print("   ⚠️  OBSTRUCTION DETECTED!")
                                    print("   💡 Solution: Check for objects within 30cm of sensor")
                                    print()
                                    
                                if d['omr'] == 'yes':
                                    print("   ⚠️  OUTSIDE MEASUREMENT RANGE!")
                                    print("   💡 Range should be 0-1000 µg/m³")
                                    print()
                                    
                        except (json.JSONDecodeError, KeyError) as e:
                            pass
                            
                time.sleep(0.01)
                
            print("=" * 50)
            print(f"📈 Summary: {reading_count} BMV080 readings processed")
            if reading_count == 0:
                print("⚠️  No BMV080 data received - check sensor duty cycle")
            
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()