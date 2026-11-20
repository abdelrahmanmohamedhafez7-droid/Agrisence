"""Predict greenhouse Tair (°C) and RHair (%) 10 minutes ahead from the last 6 readings (30 min, 5 min apart).
Usage:  from predict import predict_10min
Input : 6x10 array, oldest -> newest, columns in this exact order:
        Tair, RHair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain(0/1), Iglob
        + the timestamp (datetime) of the NEWEST reading.
"""
import numpy as np, joblib, os
_MODELS = joblib.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "greenhouse_model.joblib"))
COLS = ["Tair","RHair","CO2air","VentLee","Ventwind","Tout","Rhout","Windsp","Rain","Iglob"]

def _features(W, ts):
    hod = ts.hour + ts.minute/60
    x = np.concatenate([W.ravel(), [np.sin(2*np.pi*hod/24), np.cos(2*np.pi*hod/24)]])[None, :]
    Wr = x[:, :60].reshape(-1, 6, 10)
    d1, d3, d5 = Wr[:,-1]-Wr[:,-2], Wr[:,-1]-Wr[:,-4], Wr[:,-1]-Wr[:,0]
    mean, std = Wr.mean(1), Wr.std(1)
    t = np.arange(6) - 2.5
    slope = ((Wr - mean[:,None,:]) * t[None,:,None]).sum(1) / (t**2).sum()
    return np.hstack([x, d1, d3, d5, mean, std, slope])

def predict_10min(window, timestamp):
    W = np.asarray(window, dtype=float)
    if W.shape != (6, 10):
        raise ValueError(f"window must be 6x10 (6 readings x 10 sensors), got {W.shape}")
    if np.isnan(W).any():
        raise ValueError("NaN in window: fill short sensor gaps (e.g. repeat last good value) before predicting")
    W = W.copy(); W[:, 8] = (W[:, 8] > 0.5).astype(float)   # Rain must be 0/1
    X = _features(W, timestamp)
    out = {}
    for j, nm in enumerate(["Tair", "RHair"]):
        delta = np.mean([m.predict(X)[0] for m in _MODELS[nm].values()])
        out[nm] = float(W[-1, j] + delta)
    out["RHair"] = float(np.clip(out["RHair"], 0, 100))
    return out
