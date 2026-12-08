# simulator.py
# Makes virtual sensor readings, one every few seconds. A real sensor would send them instead
# (see README: POST /api/reading). If irrigation is ON, the soil gets wetter - like a real field.
import random
import time

KEYS = ["soil_moisture", "temperature", "light", "humidity"]

# where the readings move to in each scenario: moisture, temperature, light, humidity
SCENARIOS = {
    "Normal": (50, 26, 45, 55),
    "Soil drying": (20, 31, 45, 41),
    "Heat stress": (48, 36, 60, 30),
    "Overwatering": (85, 24, 40, 72),
}
ORDER = ["Normal", "Soil drying", "Heat stress", "Overwatering"]
AUTO = "Auto cycle"            # goes through all 4 scenarios, 10 readings each

NOISE = {"soil_moisture": 1.0, "temperature": 0.4, "light": 1.5, "humidity": 1.0}
LIMITS = {"soil_moisture": (0, 100), "temperature": (10, 45), "light": (0, 100), "humidity": (10, 90)}


class Simulator:
    def __init__(self, interval=6, running=True):
        self.interval = interval          # seconds between two readings
        self.running = running
        self.scenario = AUTO
        self.ticks = 0
        self.values = {"soil_moisture": 50.0, "temperature": 26.0, "light": 45.0, "humidity": 55.0}

    def current_scenario(self):
        if self.scenario == AUTO:
            return ORDER[(self.ticks // 10) % len(ORDER)]
        return self.scenario

    def next_reading(self, irrigation_on):
        target = SCENARIOS[self.current_scenario()]
        for name, goal in zip(KEYS, target):
            # move 20% of the way to the goal, plus a little random noise
            self.values[name] += (goal - self.values[name]) * 0.2 + random.gauss(0, NOISE[name])
        if irrigation_on:
            self.values["soil_moisture"] += 5
        for name in KEYS:
            low, high = LIMITS[name]
            self.values[name] = min(high, max(low, self.values[name]))
        self.ticks += 1
        return {name: round(self.values[name], 1) for name in KEYS}

    def info(self):
        return {"running": self.running, "scenario": self.scenario, "now": self.current_scenario(),
                "interval": self.interval, "options": [AUTO] + ORDER}


def run_forever(sim, on_reading, get_irrigation):
    """Runs in a background thread: every few seconds make a reading and hand it to on_reading."""
    while True:
        time.sleep(sim.interval)
        if not sim.running:
            continue
        try:
            on_reading(sim.next_reading(get_irrigation() == "ON"))
        except Exception as error:
            print("Simulator error:", error)
