import matplotlib
matplotlib.use("Agg") 
import matplotlib.pyplot as plt

import base64
import io

import joblib
import pandas as pd
import requests
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

model = joblib.load("model.pkl")

ROCKS = ["granite", "limestone", "sandstone", "coal", "shale", "other"]

# slope_angle and rock_type are APPROXIMATE estimates for demonstration,
# based on the general geology of each site, not surveyed measurements.
mines = [
    {"name": "Bailadila Iron Ore Mine", "lat": 18.7167, "lon": 81.2333, "slope_angle": 50, "rock_type": "other"},
    {"name": "Jharia Coal Mine", "lat": 23.7402, "lon": 86.4145, "slope_angle": 35, "rock_type": "coal"},
    {"name": "Singrauli Coalfield", "lat": 24.1992, "lon": 82.6754, "slope_angle": 30, "rock_type": "coal"},
    {"name": "Lakheri Cement Mine (Rajasthan)", "lat": 25.6621, "lon": 75.6039, "slope_angle": 40, "rock_type": "limestone"},
    {"name": "Malanjkhand Copper Mine (Madhya Pradesh)", "lat": 22.0174, "lon": 80.6856, "slope_angle": 55, "rock_type": "granite"},
    {"name": "Bharveli Manganese Mine (Madhya Pradesh)", "lat": 21.6651, "lon": 80.1856, "slope_angle": 45, "rock_type": "other"},
    {"name": "Panchpatmali Bauxite Mines (Koraput, Odisha)", "lat": 18.7656, "lon": 82.7052, "slope_angle": 45, "rock_type": "other"},
    {"name": "Jafrabad Mine (Gujarat)", "lat": 20.8575, "lon": 71.3633, "slope_angle": 35, "rock_type": "limestone"},
    {"name": "Khetri Copper Complex (Rajasthan)", "lat": 28.0176, "lon": 75.7959, "slope_angle": 50, "rock_type": "other"},
    {"name": "Nimbahera Limestone Mines (Rajasthan)", "lat": 24.6149, "lon": 74.6651, "slope_angle": 40, "rock_type": "limestone"},
    {"name": "Noamundi Iron Mine (Jharkhand)", "lat": 22.1570, "lon": 85.5316, "slope_angle": 50, "rock_type": "other"},
    {"name": "Donimalai Iron Ore Mine (Karnataka)", "lat": 15.1160, "lon": 76.6758, "slope_angle": 50, "rock_type": "other"},
]
MINES_BY_NAME = {m["name"]: m for m in mines}


def get_recent_rainfall(lat, lon):
    """Total rainfall (mm) over the last 7 days from Open-Meteo.
    Raises requests.RequestException / ValueError if unavailable."""
    resp = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "daily": "precipitation_sum",
            "past_days": 7,
            "forecast_days": 1,
            "timezone": "auto",
        },
        timeout=6,
    )
    resp.raise_for_status()
    values = resp.json()["daily"]["precipitation_sum"]
    return round(sum(v for v in values[:7] if v is not None), 1)


def make_bar_png(labels, values, colors, title, ylim=None, ylabel=None):
    fig, ax = plt.subplots(figsize=(4, 2))
    ax.bar(labels, values, color=colors)
    if ylim:
        ax.set_ylim(*ylim)
    if ylabel:
        ax.set_ylabel(ylabel)
    ax.set_title(title)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


@app.route("/")
def index():
    return render_template("index.html", mines=mines)


@app.route("/predict", methods=["POST"])
def predict():
    data = request.get_json(silent=True) or {}
    lat = data.get("lat")
    lon = data.get("lon")
    name = data.get("name", "Selected Location")

    # Get inputs
    if "rainfall" in data:
        # User supplied custom values from the form
        rainfall = data.get("rainfall")
        slope_angle = data.get("slope_angle")
        rock_type = str(data.get("rock_type", "other"))
    else:
        # Known mine: fixed slope and rock type, live rainfall
        mine = MINES_BY_NAME.get(name)
        if mine is None:
            return jsonify({"error": "Unknown location. Select a listed mine or enter values manually."}), 400
        slope_angle = mine["slope_angle"]
        rock_type = mine["rock_type"]
        try:
            rainfall = get_recent_rainfall(lat, lon)
        except (requests.RequestException, KeyError, ValueError):
            return jsonify({"error": "Could not fetch rainfall data. Please try again."}), 502

    # Validate
    try:
        slope_angle = float(slope_angle)
        rainfall = float(rainfall)
        lat = float(lat) if lat is not None else None
        lon = float(lon) if lon is not None else None
    except (TypeError, ValueError):
        return jsonify({"error": "slope_angle and rainfall must be numbers."}), 400
    if not (0 <= slope_angle <= 90) or not (0 <= rainfall <= 500):
        return jsonify({"error": "slope_angle must be 0-90 and rainfall 0-500."}), 400
    if rock_type.lower() not in ROCKS:
        rock_type = "other"

    # Predict
    row = {"slope_angle": slope_angle, "rainfall": rainfall}
    for r in ROCKS:
        row[f"rock_type_{r}"] = 1.0 if rock_type.lower() == r else 0.0
    X = pd.DataFrame([row])

    try:
        risk_pred = int(model.predict(X)[0])
        prob = float(model.predict_proba(X)[0][1] * 100)
    except Exception as e:
        app.logger.exception("Model prediction failed")
        return jsonify({"error": "Prediction failed."}), 500

    # Graphs
    graph_prob = make_bar_png(["Probability"], [prob], "red" if risk_pred else "green",
                              "Rockfall Risk Probability", ylim=(0, 100), ylabel="Risk %")
    graph_feat = make_bar_png(["Slope Angle", "Rainfall"], [slope_angle, rainfall],
                              ["blue", "orange"], "Mine Feature Values")

    return jsonify({
        "name": name,
        "lat": lat,
        "lon": lon,
        "slope_angle": slope_angle,
        "rainfall": rainfall,
        "rock_type": rock_type,
        "risk": "High" if risk_pred else "Low",
        "probability": round(prob, 2),
        "graph_prob": graph_prob,
        "graph_feat": graph_feat,
    })


if __name__ == "__main__":
    app.run(debug=True)