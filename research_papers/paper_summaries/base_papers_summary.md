# Base Papers & Topic Synthesis Summary

Quick viva/presentation reference summarizing the 5 downloaded base papers and key supporting works.

## Base Paper Alignment Matrix

1. **Guan et al. (2024) — *JobFormer*** (`base_papers/2024_JobFormer_...pdf`)
   - *Problem:* Heterogeneous gap between noisy job descriptions and compact user skill profiles.
   - *Method:* Local-global attention Transformer with two-stage skill-aware recall and ranking.
   - *Use in Project:* Reference for our skill-normalized occupation-user compatibility layer.
2. **Senger et al. (2024) — *Computational Job Market Analysis Survey*** (`base_papers/2024_Deep_Learning_based_...pdf`)
   - *Problem:* Fragmented skill definitions and datasets across NLP job-market research.
   - *Method:* Comprehensive taxonomy, dataset catalog, and methodology survey.
   - *Use in Project:* Justifies our hard/soft/domain skill taxonomy structure.
3. **Tzimas et al. (2024) — *From Data to Insight*** (`base_papers/2024_From_Data_to_Insight_...pdf`)
   - *Problem:* Turning noisy raw job ads into reliable labour-market intelligence.
   - *Method:* End-to-end extraction, cleaning, normalization, deduplication, ontology-driven NLP/ML.
   - *Use in Project:* Direct architectural blueprint for `data_pipeline/`.
4. **Kim (2025) — *Unemployment Dynamics Forecasting*** (`base_papers/2025_Unemployment_Dynamics_...pdf`)
   - *Problem:* Selecting interpretable ML models for timely macroeconomic unemployment forecasts.
   - *Method:* Linear, SGD, RF, XGBoost, CatBoost, SVR, LSTM + CV + SHAP.
   - *Use in Project:* Validates our multi-model benchmark against baselines on World Bank data.
5. **Faruque et al. (2026) — *Student Assessment & Career Guidance*** (`base_papers/2026_An_Integrated_System_...pdf`)
   - *Problem:* Students struggling to align skills, academics, and IT career trajectories.
   - *Method:* MLP career predictor integrated into a PostgreSQL web platform with real-time chat.
   - *Use in Project:* Validates combining ML prediction, DB-backed web UI, and interactive guidance.
