# Forecasting, Turning-Point, NLP & Recommendation Methodology

## 1. Time-Series Forecasting & Leakage Prevention

```mermaid
flowchart LR
    TS["Regular Series (sorted by date)"] --> SPLIT["Chronological Split\n(Train -> Val -> Untouched Test)"]
    SPLIT --> BASE["Baselines\n(Naive, Seasonal Naive, MA, Drift)"]
    SPLIT --> STAT["Statistical\n(ARIMA, SARIMA, ETS, Prophet*)"]
    SPLIT --> ML["ML Regressors\n(Ridge, RF, XGBoost)"]
    BASE --> SEL["Validation Selection\n(Lowest RMSE, tie-break sMAPE)"]
    STAT --> SEL
    ML --> SEL
    SEL --> BT["Rolling-Origin Backtest + Untouched Test Eval"]
    BT --> PI["Residual-Calibrated / Native Prediction Intervals"]
    PI --> SAVE["Persist Joblib Artifact + Forecast Rows"]
```

- **Zero shuffling:** All splits strictly preserve temporal order.
- **Zero future leakage:** Lag, rolling mean/std, and growth features use `.shift(1)` or earlier; multi-step ML forecasting feeds recursive predictions only.
- **Zero-safe MAPE:** MAPE is suppressed (`null`) whenever actual values are zero or near zero; `sMAPE`, `MAE`, and `RMSE` remain valid.
- **Minimum observation gate:** Series with `< 6` observations return `insufficient_data` instead of fabricating predictions.
- **Calibrated intervals:** Native `conf_int` for ARIMA/SARIMA; residual dispersion scaled by `√h` for ETS/baselines/ML (out-of-sample holdout calibration when series length ≥ 12).

## 2. Industry Growth Regimes & Turning-Point Detection

- Computes YoY, MoM (monthly series), CAGR, rolling 12-month growth, acceleration, and volatility.
- Applies **Savitzky-Golay smoothing** followed by first-derivative slope analysis requiring **persistent reversal** (`4` consecutive monthly or `2` annual periods).
- Distinguishes `observed_historical` turning points from `forecast_window` turning windows and always returns uncertainty windows (`window_start` to `window_end`).

## 3. NLP Skill Extraction & Normalized Demand Shares

- Cleans HTML/whitespace, runs regex phrase matching with non-word boundaries (preserving `C++`, `CI/CD`, `Node.js`), normalizes synonyms (`JS→JavaScript`, `Postgres→PostgreSQL`, `ML→Machine Learning`, `K8s→Kubernetes`), and computes corpus TF-IDF n-grams.
- Forecasts **normalized skill demand share** (`posting_count / total_postings`) rather than raw mentions to avoid volume-swing bias.

## 4. Hybrid Career Recommendations

Configurable heuristic defaults (not hiring probabilities, zero protected attributes):
- Skill compatibility (cosine similarity + core coverage): **40%**
- Interest compatibility: **20%**
- Employment outlook (stored forecast growth): **20%**
- Experience alignment: **10%**
- Location preference: **10%**
