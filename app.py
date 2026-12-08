# app.py
# The web server. Run:  python app.py   then open  http://127.0.0.1:2000
#
# Every reading (from the simulator, a real sensor, or typed by hand) goes through the same steps:
#   readings -> Decision Tree -> RAG -> LLM -> saved in the database -> shown live on the page
# A person can then approve / reject it and add extra information. All of it is saved too.
import os
import io
import csv
import json
import time
import threading

# go to the project folder first, so data/ and outputs/ are found from anywhere
os.chdir(os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_from_directory, Response

import db
import rag
import llm
import simulator
from train_model import train, FEATURES

app = Flask(__name__, static_folder="static", static_url_path="/static")

tree, metrics = train()
print("Decision Tree ready. Test accuracy:", metrics["accuracy"])
db.setup()

sim = simulator.Simulator(
    interval=float(os.environ.get("SIM_INTERVAL", 6)),       # seconds between readings
    running=os.environ.get("SIM", "on") != "off")            # SIM=off starts with the simulator paused

state_lock = threading.Lock()      # so two readings never change the irrigation at the same time
SAFETY_MOISTURE = 65               # if irrigation is ON and the soil is wetter than this, stop it

# the LLM answer is reused for 60 seconds while the state and the passages stay the same
# (this keeps the free Groq limit safe and the page fast)
llm_cache = {"status": None, "ids": None, "answer": "", "mode": "", "time": 0}

# allowed range of each sensor value (a bad value is refused)
RANGES = {"soil_moisture": (0, 100), "temperature": (-20, 60), "light": (0, 200), "humidity": (0, 100)}


def get_answer(status, readings, found, force):
    ids = [p["id"] for p in found]
    same = llm_cache["status"] == status and llm_cache["ids"] == ids
    if same and not force and time.time() - llm_cache["time"] < 60:
        return llm_cache["answer"], llm_cache["mode"]
    prompt = rag.make_prompt(status, readings, found)
    answer, mode = llm.explain(status, prompt, found)
    llm_cache.update(status=status, ids=ids, answer=answer, mode=mode, time=time.time())
    return answer, mode


def process_reading(readings, source, field_id="Field-01", force_llm=False):
    """The whole pipeline for one reading. Saves it in the database and returns it."""
    status = str(tree.predict([[readings[name] for name in FEATURES]])[0])
    found = rag.retrieve(status, readings)
    answer, mode = get_answer(status, readings, found, force_llm)

    with state_lock:
        irrigation = db.get_state("irrigation", "OFF")
        safety_stop = irrigation == "ON" and readings["soil_moisture"] > SAFETY_MOISTURE
        if safety_stop:
            irrigation = "OFF"
            db.set_state("irrigation", "OFF")
        reading_id = db.save_reading({
            "field_id": field_id, "source": source, **readings,
            "status": status, "action": llm.ACTION[status],
            "passages": [{"id": p["id"], "score": p["score"], "src": p["src"], "text": p["text"]} for p in found],
            "answer": answer, "llm_mode": mode, "irrigation": irrigation})
        if safety_stop:
            db.add_note(reading_id, "system", "Safety stop", "Irrigation turned OFF",
                        f"Soil moisture is above {SAFETY_MOISTURE}%, so the program stopped the irrigation.", True)
    return db.get_reading(reading_id)


def read_numbers(data):
    """Get the 4 sensor numbers from the request. Raises ValueError with a clear message."""
    readings = {}
    for name in FEATURES:
        try:
            value = float(data[name])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"{name} is missing or not a number")
        low, high = RANGES[name]
        if not low <= value <= high:                  # also catches nan and inf
            raise ValueError(f"{name} must be between {low} and {high}")
        readings[name] = value
    return readings


def clean(text, limit):
    return str(text or "").strip()[:limit]


def error(message, code=400):
    return jsonify({"error": message}), code


# ---------- pages ----------

@app.route("/")
def home():
    return send_from_directory("static", "index.html")


# ---------- live data ----------

@app.route("/api/live")
def live():
    """The page asks for this every 2 seconds."""
    return jsonify({
        "server_time": db.now(),
        "latest": db.latest_reading(),
        "history": db.recent(30),
        "irrigation": db.get_state("irrigation", "OFF"),
        "simulator": sim.info(),
        "total": db.stats()["total"],
    })


@app.route("/api/reading", methods=["POST"])
def new_reading():
    """A real sensor (or a person with the manual form) sends one reading here."""
    data = request.get_json(silent=True) or {}
    try:
        readings = read_numbers(data)
    except ValueError as problem:
        return error(str(problem))
    source = data.get("source") if data.get("source") in ("manual", "sensor") else "manual"
    field_id = clean(data.get("field_id"), 40) or "Field-01"
    return jsonify(process_reading(readings, source, field_id, force_llm=True)), 201


@app.route("/api/simulator", methods=["POST"])
def control_simulator():
    data = request.get_json(silent=True) or {}
    if "running" in data:
        sim.running = bool(data["running"])
    if "scenario" in data:
        if data["scenario"] not in sim.info()["options"]:
            return error("unknown scenario")
        sim.scenario = data["scenario"]
    return jsonify(sim.info())


# ---------- person: approve / reject, extra information ----------

@app.route("/api/readings/<int:reading_id>/decision", methods=["POST"])
def decide(reading_id):
    decision = (request.get_json(silent=True) or {}).get("decision")
    if decision not in ("approved", "rejected"):
        return error("decision must be approved or rejected")
    reading = db.get_reading(reading_id)
    if reading is None:
        return error("reading not found", 404)

    with state_lock:
        if not db.set_decision(reading_id, decision):
            return error("this reading already has a decision", 409)
        # irrigation changes ONLY after a person approves
        if decision == "approved":
            db.set_state("irrigation", "ON" if reading["status"] == "NEEDS_WATER" else "OFF")
        irrigation = db.get_state("irrigation", "OFF")

    # the digital twin file (same as before)
    reading = db.get_reading(reading_id)
    twin = {
        "field_id": reading["field_id"], "time": db.now(), "reading_id": reading_id,
        "sensors": {name: reading[name] for name in FEATURES},
        "status": reading["status"], "recommended_action": reading["action"],
        "passages_used": [p["id"] for p in reading["passages"]],
        "llm_mode": reading["llm_mode"], "human_decision": decision, "irrigation": irrigation,
    }
    os.makedirs("outputs", exist_ok=True)
    with open("outputs/twin_state.json", "w") as f:
        json.dump(twin, f, indent=2)
    return jsonify({"reading": reading, "irrigation": irrigation})


@app.route("/api/readings/<int:reading_id>/notes", methods=["POST"])
def add_note(reading_id):
    if db.get_reading(reading_id) is None:
        return error("reading not found", 404)
    data = request.get_json(silent=True) or {}
    author = clean(data.get("author"), 40) or "Anonymous"
    observation = clean(data.get("observation"), 100)
    action_taken = clean(data.get("action_taken"), 100)
    note = clean(data.get("note"), 1000)
    if not (observation or action_taken or note):
        return error("write a note or pick what you see or did")
    db.add_note(reading_id, author, observation, action_taken, note)
    return jsonify(db.get_reading(reading_id)), 201


# ---------- saved data ----------

@app.route("/api/readings")
def list_readings():
    def number(name, default, biggest):
        try:
            return max(0, min(int(request.args.get(name, default)), biggest))
        except ValueError:
            return default
    total, rows = db.list_readings(
        limit=number("limit", 25, 200), offset=number("offset", 0, 10**9),
        status=request.args.get("status", ""), source=request.args.get("source", ""),
        only_notes=request.args.get("notes") == "1")
    return jsonify({"total": total, "rows": rows})


@app.route("/api/readings/<int:reading_id>")
def one_reading(reading_id):
    reading = db.get_reading(reading_id)
    return jsonify(reading) if reading else error("reading not found", 404)


@app.route("/api/stats")
def stats():
    return jsonify(db.stats())


def safe_cell(value):
    """A cell that starts with = + - @ can run as a formula in Excel, so we put a ' in front."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


@app.route("/api/export.csv")
def export_csv():
    columns = ["id", "created_at", "field_id", "source", "soil_moisture", "temperature", "light", "humidity",
               "status", "action", "irrigation", "decision", "llm_mode", "answer", "passages", "notes"]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for r in db.all_for_csv():
        writer.writerow([safe_cell(r[c]) for c in columns])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=irrigation_saved_data.csv"})


@app.route("/api/metrics")
def get_metrics():
    return jsonify(metrics)


if __name__ == "__main__":
    # the simulator runs in the background and sends a new reading every few seconds
    threading.Thread(
        target=simulator.run_forever,
        args=(sim, lambda readings: process_reading(readings, "simulator"),
              lambda: db.get_state("irrigation", "OFF")),
        daemon=True).start()

    port = int(os.environ.get("PORT", 2000))
    print(f"Open http://127.0.0.1:{port}   (a new reading every {sim.interval} seconds)")
    # 0.0.0.0 = other computers on the same network can open it too. Use 127.0.0.1 to keep it private.
    app.run(host=os.environ.get("HOST", "0.0.0.0"), port=port, threaded=True)
