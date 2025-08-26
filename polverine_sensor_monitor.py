#!/usr/bin/env python3
"""
Polverine Dual Sensor Monitor
Displays real-time readings from BMV080 (Particulate Matter) and BME690 (Air Quality) sensors
"""

import serial
import serial.tools.list_ports
import time
import json
import argparse
from datetime import datetime
import sys

class PolverineSensorMonitor:
    def __init__(self, port=None, baud=115200):
        self.port = port or self.find_polverine_port()
        self.baud = baud
        self.ser = None
        
        # Counters
        self.bmv080_count = 0
        self.bme690_count = 0
        self.other_count = 0
        
        # Latest readings for summary display
        self.latest_bmv080 = None
        self.latest_bme690 = None
        
    def find_polverine_port(self):
        """Find the Polverine device port"""
        ports = serial.tools.list_ports.comports()
        for port in ports:
            if "USB JTAG/serial debug unit" in port.description:
                return port.device
        return None
    
    def connect(self):
        """Connect to the Polverine device"""
        if not self.port:
            print("❌ No Polverine device found. Available ports:")
            for p in serial.tools.list_ports.comports():
                print(f"   {p.device} - {p.description}")
            return False
            
        print(f"📡 Found Polverine at: {self.port}")
        print(f"🔌 Connecting at {self.baud} baud...")
        
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=1.0)
            print("✅ Connected! Reading sensor data (Ctrl+C to stop)...")
            print("⏳ First readings expected within ~60 seconds (duty cycle)")
            print("=" * 80)
            return True
        except serial.SerialException as e:
            print(f"❌ Connection failed: {e}")
            return False
    
    def display_bmv080_reading(self, data, timestamp):
        """Display BMV080 particulate matter reading"""
        self.bmv080_count += 1
        self.latest_bmv080 = data
        d = data['data']
        
        print(f"\n🌬️  BMV080 PARTICULATE MATTER #{self.bmv080_count} [{timestamp}]")
        print(f"   🔗 Device ID: {d['ID']}")
        print(f"   ⏱️  Runtime: {d['R']:.1f} seconds")
        print(f"   🌡️  Temperature: {d['T']:.1f}°C")
        print(f"   📊 PM Concentrations:")
        print(f"      • PM1.0:  {d['PM1']:.0f} µg/m³")
        print(f"      • PM2.5:  {d['PM25']:.0f} µg/m³") 
        print(f"      • PM10:   {d['PM10']:.0f} µg/m³")
        print(f"   ⚙️  Duty Cycle: {d['dcp']} seconds")
        
        # Status indicators
        status = []
        if d.get('obst') == 'yes':
            status.append("⚠️ OBSTRUCTED")
        if d.get('omr') == 'yes':
            status.append("⚠️ OUT OF RANGE")
        if status:
            print(f"   🚨 Status: {' | '.join(status)}")
        else:
            print(f"   ✅ Status: Normal")
            
    def display_bme690_reading(self, data, timestamp):
        """Display BME690 air quality reading"""
        self.bme690_count += 1
        self.latest_bme690 = data
        d = data['data']
        
        print(f"\n🌡️  BME690 AIR QUALITY #{self.bme690_count} [{timestamp}]")
        print(f"   🔗 Device ID: {d['ID']}")
        print(f"   ⏱️  Runtime: {d['R']:.2f} seconds")
        print(f"   🌡️  Environmental:")
        print(f"      • Temperature: {d['T']:.2f}°C")
        print(f"      • Humidity:    {d['H']:.1f}% RH")
        print(f"      • Pressure:    {d['P']:.1f} hPa")
        print(f"   🫁 Air Quality:")
        print(f"      • IAQ Index:   {d['IAQ']:.1f} (accuracy: {d['ACC']:.0f})")
        print(f"      • CO2 equiv:   {d['CO2']:.0f} ppm")
        print(f"      • VOC equiv:   {d['VOC']:.2f} ppm")
        
        # Additional data if present
        if 'mtof' in d:
            print(f"   ⚙️  Temp Offset: {d['mtof']:.2f}°C")
        if 'ltdt' in d:
            print(f"   ⚙️  Loop Delay: {d['ltdt']} ms")
            
        # IAQ interpretation
        iaq = d['IAQ']
        if iaq <= 50:
            iaq_status = "🟢 Excellent"
        elif iaq <= 100:
            iaq_status = "🟡 Good"  
        elif iaq <= 150:
            iaq_status = "🟠 Lightly Polluted"
        elif iaq <= 200:
            iaq_status = "🔴 Moderately Polluted"
        elif iaq <= 300:
            iaq_status = "🔴 Heavily Polluted"
        else:
            iaq_status = "🔴 Severely Polluted"
        print(f"   📈 Air Quality: {iaq_status}")
    
    def display_summary(self):
        """Display current summary of latest readings"""
        print(f"\n📊 CURRENT READINGS SUMMARY:")
        
        if self.latest_bmv080:
            d = self.latest_bmv080['data']
            print(f"   🌬️  PM: PM1={d['PM1']:.0f} PM2.5={d['PM25']:.0f} PM10={d['PM10']:.0f} µg/m³")
        else:
            print(f"   🌬️  PM: No BMV080 data yet")
            
        if self.latest_bme690:
            d = self.latest_bme690['data']
            print(f"   🌡️  AQ: T={d['T']:.1f}°C H={d['H']:.1f}% IAQ={d['IAQ']:.0f} CO2={d['CO2']:.0f}ppm")
        else:
            print(f"   🌡️  AQ: No BME690 data yet")
            
        print(f"   📈 Total: BMV080={self.bmv080_count} BME690={self.bme690_count}")
    
    def run(self):
        """Main monitoring loop"""
        if not self.connect():
            return
            
        try:
            last_summary = time.time()
            
            while True:
                if self.ser.in_waiting > 0:
                    try:
                        line = self.ser.readline().decode('utf-8', errors='ignore').strip()
                        if line:
                            timestamp = datetime.now().strftime("%H:%M:%S")
                            
                            # Skip boot/debug messages
                            if any(skip in line for skip in ['boot:', 'ESP-ROM:', 'rst:', 'load:', 'entry']):
                                continue
                                
                            try:
                                data = json.loads(line)
                                topic = data.get('topic', 'unknown')
                                
                                if topic == 'bmv080':
                                    self.display_bmv080_reading(data, timestamp)
                                elif topic == 'bme690':
                                    self.display_bme690_reading(data, timestamp)
                                else:
                                    self.other_count += 1
                                    print(f"📋 [{timestamp}] Other: {topic}")
                                    print(f"   {json.dumps(data, indent=2)}")
                                    
                            except json.JSONDecodeError:
                                # Skip non-JSON lines (debug output)
                                if len(line) > 20 and not line.startswith('I (') and not line.startswith('E ('):
                                    self.other_count += 1
                                    print(f"📝 [{timestamp}] Raw: {line}")
                                    
                    except Exception as e:
                        print(f"📝 [{datetime.now().strftime('%H:%M:%S')}] Serial read error: {e}")
                
                # Show summary every 30 seconds
                if time.time() - last_summary > 30:
                    self.display_summary()
                    last_summary = time.time()
                    
                time.sleep(0.01)
                
        except KeyboardInterrupt:
            print(f"\n\n🛑 Monitoring stopped by user")
            self.display_summary()
            print(f"\n📊 Final Summary:")
            print(f"   BMV080 readings: {self.bmv080_count}")
            print(f"   BME690 readings: {self.bme690_count}")
            print(f"   Other messages: {self.other_count}")
            print(f"   Total messages: {self.bmv080_count + self.bme690_count + self.other_count}")
            
        except Exception as e:
            print(f"❌ Error: {e}")
            
        finally:
            if self.ser and self.ser.is_open:
                self.ser.close()
                print("🔌 Serial connection closed")

def main():
    parser = argparse.ArgumentParser(description='Monitor Polverine dual sensor readings')
    parser.add_argument('-p', '--port', help='Serial port (auto-detect if not specified)')
    parser.add_argument('-b', '--baud', type=int, default=115200, help='Baud rate (default: 115200)')
    args = parser.parse_args()
    
    print("🔬 Polverine Dual Sensor Monitor")
    print("   BMV080: Particulate Matter (PM1, PM2.5, PM10)")
    print("   BME690: Air Quality (Temperature, Humidity, IAQ, CO2, VOC)")
    print("=" * 60)
    
    monitor = PolverineSensorMonitor(port=args.port, baud=args.baud)
    monitor.run()

if __name__ == "__main__":
    main()