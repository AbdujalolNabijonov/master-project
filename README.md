# Smart Irrigation & Precision Agriculture
Live sensors + Decision Tree + RAG + LLM (Groq) + Digital Twin dashboard + SQLite database

## Run on your computer
    pip install -r requirements.txt
    python app.py
Open http://127.0.0.1:2000 in the browser.
(On a Mac use `python3` and `python3 -m pip` if `python` / `pip` are not found.)

## What the page does
- **Live dashboard tab**: a new sensor reading arrives every 6 seconds and the page updates by itself
  (no refresh). Each reading goes through the Decision Tree, RAG and the LLM.
  A person can **approve or reject** the action and **add their own information** (name, what they see in
  the field, what they did, a note). Irrigation turns ON only after a person approves.
  If irrigation is ON and the soil gets wetter than 65%, the program stops it (safety stop) and writes a note.
- **Saved data tab**: everything is saved automatically in the database. Filter by status / source / notes,
  click a row to see the LLM answer and the notes, add more notes, download everything as CSV.
- The simulator can be paused, or set to one scenario, with the controls at the top of the live tab.
  "Enter a reading by hand" lets you type your own numbers.

## Real sensors
A real sensor sends its 4 numbers to the server with an HTTP POST:

    curl -X POST http://127.0.0.1:2000/api/reading -H "Content-Type: application/json" \
         -d '{"soil_moisture": 22, "temperature": 33, "light": 55, "humidity": 35, "source": "sensor"}'

`python send_reading.py` does the same from Python. Pause the simulator when you use real sensors.

## Database
SQLite, one file: `data/irrigation.db` (made automatically, nothing to install).
Tables: `readings` (every reading + Decision Tree result + RAG passages + LLM answer + approve/reject),
`notes` (information added by people), `state` (irrigation ON/OFF).
To start with an empty database: stop the server and delete `data/irrigation.db`.
To look inside: open the file with "DB Browser for SQLite", or download the CSV from the Saved data tab.

## Live LLM answers with Groq (free)
Without a key the dashboard uses offline mode (a badge shows which mode ran). For live answers:
get a free key at https://console.groq.com and make a file named `.env` next to `app.py`:

    GROQ_API_KEY=your-key-here

The answer is reused for 60 seconds while the state stays the same, to stay inside the free limit.
If a model name stops working (404), set `GROQ_MODEL=...` in `.env` (names: console.groq.com/docs/models).
On a Mac, if you get an SSL certificate error:  python3 -m pip install certifi
Do not share the zip after you add your `.env` file.

## Options (environment variables)
    PORT=2000          port of the web page
    HOST=0.0.0.0       0.0.0.0 = other computers on the same network can open it; 127.0.0.1 = only this computer
    SIM_INTERVAL=6     seconds between simulator readings
    SIM=off            start with the simulator paused

## Files
    app.py                  web server (Flask): pipeline, API, saves to the database
    db.py                   the database (SQLite)
    simulator.py            virtual sensors, one reading every few seconds
    generate_data.py        makes data/irrigation_dataset.csv (500 rows) for training
    train_model.py          Decision Tree (depth 4, 80/20 split); app.py trains it on start
    rag.py                  TF-IDF search in data/kb.json, top 2 passages
    llm.py                  Groq call + offline fallback
    send_reading.py         example of a real sensor sending data
    data/irrigation_dataset.csv   training data
    data/kb.json            12 researched passages with sources
    static/index.html, style.css, app.js   the dashboard (runs in the browser)
    outputs/twin_state.json written when a person approves or rejects a reading
