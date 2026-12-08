# send_reading.py
# Shows how a REAL sensor (Arduino, ESP32, Raspberry Pi...) sends data to the dashboard.
# It sends one reading to the server. Run the server first (python app.py), then:
#   python send_reading.py                      -> sends a sample reading
#   python send_reading.py 22 33 55 35          -> soil moisture, temperature, light, humidity
# The reading is saved in the database with source "sensor" and appears on the page by itself.
import sys
import json
import urllib.request

SERVER = "http://127.0.0.1:2000/api/reading"

values = [float(v) for v in sys.argv[1:5]] if len(sys.argv) >= 5 else [22, 33, 55, 35]
data = {
    "soil_moisture": values[0], "temperature": values[1], "light": values[2], "humidity": values[3],
    "source": "sensor", "field_id": "Field-01",
}
request = urllib.request.Request(SERVER, data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
with urllib.request.urlopen(request) as response:
    reading = json.load(response)
print("saved as reading", reading["id"], "->", reading["status"])
