# Operational current-state classifier — simulated decision support

Protocol: operational-current-state-v1. Generator: synthetic-operational-missions-v1.
Created 07/11/2026. Inputs and assumed rules are frozen in ../manifest.json.
Target: maximum current engineering-envelope severity, not future incident probability.

Nine features: altitude_m, distance_controller_m, pressure_pa, temperature_c,
wind_m_s, battery_ratio, drain_wh_s, motor_health, gps_quality.
Altitude is constant within each 2D mission; pressure uses a reference atmosphere
plus simulated deviations. No physical motor, aircraft or sensor calibration.

Train: 120 complete missions/7200 rows, seeds7100..7219.
Validation:30/1800, seeds7300..7329. Test:60/3600, seeds7600..7659.
Early fixture opened part of planned7400-range; that range is development-only.
Unit fixtures now use separate17100/17300/17400 engineering ranges.

XGBoost selected on validation macroF1 .928254 before test. Test:
- Decision Tree F1 .935107; Critical recall .971464;23 missedCritical rows.
- Random Forest F1 .950680; Critical recall .972705;22 missedCritical rows.
- Selected XGBoost F1 .917355; Critical recall .750620;201/806 missedCritical rows.
- Defining rule F1=1; no missedCritical rows. It is an oracle for these rule labels.

XGBoost misses6/74 contiguousCritical episodes and allCritical observations in
3/54 missions containingCritical. Episodes within a mission are correlated; the
independent evaluation unit is the whole mission. See ../test_mission_audit.json.
False high/critical alerts:26/1832 Low/Medium observations,260 sampledseconds.
The probability outputs are uncalibrated class probabilities, not accident rates.

Keep the validation-selected model; do not switch to RF based on these test results.
No ML benefit over the defining rule or improvement to mission outcomes demonstrated.
Human panel shows AI separately, retains threshold warnings when ML underestimates,
and issues no flight command. No autonomous M4 or realUAV validation.

Artifacts: dataset.csv hash in report.json; models/test_predictions.csv;
source_snapshot.zip and manifest.json; test_mission_audit.json. Re-running the
same seeds is reproduction, not a fresh independent test for tuning.
