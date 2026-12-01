import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

rng = np.random.default_rng(42)
N = 3000

# Rock weakness: 0 = strong/stable, 1 = weak/fractured
ROCK_WEAKNESS = {
    "granite": 0.10,
    "limestone": 0.35,
    "sandstone": 0.50,
    "coal": 0.70,
    "shale": 0.90,
    "other": 0.50,
}

# Generate features
slope = rng.integers(5, 91, N)                        
rain = np.clip(rng.exponential(scale=80, size=N), 0, 500) 
rock = rng.choice(list(ROCK_WEAKNESS), N)
weak = np.array([ROCK_WEAKNESS[r] for r in rock])

# Risk rule + noise
score = (
    0.07 * (slope - 45)        # steeper slope
    + 0.012 * (rain - 100)     # more rain
    + 2.0 * (weak - 0.5)       # weaker rock
    + 0.0001 * (slope - 45) * (rain - 100) 
    + rng.normal(0, 0.8, N)    # real-world randomness
)
prob = 1 / (1 + np.exp(-score))
risk = (rng.random(N) < prob).astype(int)

df = pd.DataFrame({"slope_angle": slope, "rainfall": rain.round(1),
                   "rock_type": rock, "rockfall_risk": risk})
df.to_csv("rockfall_data.csv", index=False)
print(f"Dataset: {len(df)} rows, high-risk share = {risk.mean():.2f}")

# Features for the model
X = pd.get_dummies(df[["slope_angle", "rainfall", "rock_type"]], columns=["rock_type"])
for r in ROCK_WEAKNESS:
    if f"rock_type_{r}" not in X:
        X[f"rock_type_{r}"] = 0
X = X[["slope_angle", "rainfall"] + [f"rock_type_{r}" for r in ROCK_WEAKNESS]].astype(float)
y = df["rockfall_risk"]

# Train / test split
X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
model = RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42, n_jobs=-1)
model.fit(X_tr, y_tr)

# Evaluate
pred = model.predict(X_te)
print(classification_report(y_te, pred, target_names=["low", "high"]))
print("Confusion matrix:\n", confusion_matrix(y_te, pred))
print("\nFeature importance:")
print(pd.Series(model.feature_importances_, index=X.columns).sort_values(ascending=False).round(3))

# Save
joblib.dump(model, "model.pkl")
print("\nSaved model.pkl")