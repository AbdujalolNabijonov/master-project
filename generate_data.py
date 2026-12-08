# generate_data.py
# Makes fake (simulated) sensor data and saves it to data/irrigation_dataset.csv
# 500 rows. Every row gets a label from one fixed rule (see get_label).
import csv
import datetime
import numpy as np

rng = np.random.default_rng(42)      # fixed seed -> same data every time
noise = rng.normal                   # noise(mean, spread) gives a random number


def get_label(moisture, temp, humidity):
    """The rule that decides the label of every row."""
    if moisture > 70:
        return "RISK_OF_ROT"
    if moisture < 30 or (temp > 30 and humidity < 40):
        return "NEEDS_WATER"
    return "OPTIMAL"


def make_reading(scenario, i):
    """One sensor reading. i goes from 0 to 1 while the scenario develops."""
    if scenario == "NORMAL":
        moisture = noise(50, 8)
        temp = noise(26, 1.5)
        light = noise(45, 4)
        humidity = noise(55, 5)
    elif scenario == "SOIL_DRYING":
        moisture = 50 - i * 42 + noise(0, 1.5)
        temp = 26 + i * 6 + noise(0, 0.5)
        light = noise(45, 4)
        humidity = 55 - i * 22 + noise(0, 1.5)
    elif scenario == "OVERWATERING":
        moisture = min(100, 45 + i * 55 + noise(0, 2))
        temp = noise(24, 1)
        light = noise(40, 4)
        humidity = min(80, 55 + i * 25)
    else:  # HEAT_STRESS
        moisture = noise(48, 6)
        temp = 30 + i * 7 + noise(0, 0.6)
        light = noise(60, 5)
        humidity = 46 - i * 14 + noise(0, 1.5)
    return max(0, moisture), max(0, temp), max(0, light), max(0, humidity)


# how many rows each scenario gets
SCENARIOS = [("NORMAL", 200), ("SOIL_DRYING", 140), ("OVERWATERING", 80), ("HEAT_STRESS", 80)]

time = datetime.datetime(2026, 9, 29, 6, 0, 0)
rows = []
for scenario, count in SCENARIOS:
    for k in range(count):
        m, t, l, h = make_reading(scenario, k / count)
        label = get_label(m, t, h)
        rows.append(["Field-01", time, round(m, 2), round(t, 2), round(l, 2), round(h, 2), scenario, label])
        time += datetime.timedelta(minutes=10)      # one reading every 10 minutes

with open("data/irrigation_dataset.csv", "w", newline="") as f:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["field_id", "timestamp", "soil_moisture", "temperature", "light", "humidity", "scenario", "label"])
    writer.writerows(rows)

print("saved", len(rows), "rows")
