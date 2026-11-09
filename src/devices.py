"""The devices a MedLink patient can wear, and what each one actually measures.

Most patients are not in hospital: they are at home, at work or out and about, and wear only a
smartwatch or a fitness band. Those give heart rate all the time but SpO2 only now and then (to
save battery), and no blood pressure, core temperature or glucose. Hospital ward patients are on
a bedside monitor with every vital sign.

Minutes between readings for each vital sign (None = not measured by this device).
"""
DEVICES = {
    "smartwatch":       {"heart_rate": 1, "spo2": 10, "systolic_bp": None, "temperature": None, "glucose": None},
    "fitness band":     {"heart_rate": 1, "spo2": 30, "systolic_bp": None, "temperature": None, "glucose": None},
    "hospital monitor": {"heart_rate": 1, "spo2": 1, "systolic_bp": 60, "temperature": 60, "glucose": 240},
}
LABELS = {"smartwatch": "Smartwatch", "fitness band": "Fitness band", "hospital monitor": "Hospital bedside monitor"}
WEARABLES = ("smartwatch", "fitness band")       # community patients: home, work, out and about

# When a watch sees a worrying value it re-checks SpO2 every minute for a while (adaptive sampling):
# battery is saved on normal days, but an emergency is confirmed within minutes.
RECHECK_MINUTES = 15
RECHECK_SPO2_BELOW = 92          # 90 for COPD patients, whose usual SpO2 is lower
RECHECK_HR_ABOVE = 120           # at rest

# Watch-only decision (experiments/watch_model.py): NEWS2 points of heart rate + SpO2 >= 4 on two
# readings in a row. Without blood pressure and temperature a watch cannot confirm "Critical",
# so the alert asks the clinician to confirm (call the patient, arrange a full set of observations).
WATCH_ALERT_SCORE = 4
WATCH_CONFIRM_WITHIN_MINUTES = 5

# Columns a watch-only model could use (compared in experiments/watch_model.py, not deployed).
WATCH_FEATURES = ["heart_rate", "spo2", "hr_change", "spo2_change", "hr_avg_3", "spo2_avg_3"]
