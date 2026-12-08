# rag.py
# My own small RAG (no library, no vector database).
#   1. data/kb.json has 12 short passages from researched sources.
#   2. TF-IDF turns every passage into a vector.
#   3. We search with a query that depends on the Decision Tree result, and keep the top 2 passages.
import json
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

with open("data/kb.json") as f:
    passages = json.load(f)

vectorizer = TfidfVectorizer(stop_words="english")
passage_vectors = vectorizer.fit_transform([p["text"] for p in passages])

# search words for each state
QUERY = {
    "OPTIMAL": "adequate soil moisture allowable depletion no irrigation needed monitor root zone probe",
    "NEEDS_WATER": "irrigate soil moisture depletion available water irrigation scheduling when to irrigate",
    "RISK_OF_ROT": "excess soil moisture waterlogging oxygen root rot overirrigation stop irrigation",
}


def retrieve(state, readings, top=2):
    """Return the best `top` passages for this state and these readings."""
    query = QUERY[state]
    # hot and dry air: also look for passages about water demand
    if state == "NEEDS_WATER" and readings["temperature"] > 30 and readings["humidity"] < 40:
        query += " high temperature low humidity vapor pressure deficit evaporation demand"

    scores = cosine_similarity(vectorizer.transform([query]), passage_vectors)[0]
    best = sorted(range(len(passages)), key=lambda i: scores[i], reverse=True)[:top]

    result = []
    for i in best:
        p = dict(passages[i])
        p["score"] = round(float(scores[i]), 2)
        result.append(p)
    return result


def make_prompt(state, readings, found):
    """The text we send to the LLM. It only gets the retrieved passages."""
    context = "\n".join(f"[{p['id']}] {p['text']}" for p in found)
    return (
        f"A Decision Tree classified the field as {state}. "
        f"Readings: soil moisture {readings['soil_moisture']}%, temperature {readings['temperature']} C, "
        f"light {readings['light']}k lux, humidity {readings['humidity']}%.\n"
        f"Answer using ONLY these passages and cite their ids in brackets:\n{context}\n"
        "Write a 2-sentence recommendation for the farmer. Do not repeat the sensor numbers."
    )
