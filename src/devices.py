"""The devices a MedLink patient can wear, and what each one actually measures.

Most patients are not in hospital: they are at home, at work or out and about. Everyone in the
community wears a smartwatch or a fitness band; patients whose condition needs it also get an add-on:
  * a cuffless BP bracelet (high blood pressure, heart failure): blood pressure a few times a day,
    when the wearer is still (e.g. the Hilo bracelet, a CE-marked class IIa medical device)
  * a continuous glucose sensor, CGM (diabetes): glucose every 5 minutes (e.g. Dexcom G7, used in the NHS)
Hospital ward patients are on a bedside monitor with every vital sign.

Minutes between readings for each measurement (None = not measured by this device).
  resp_rate          breathing rate: a watch measures it while the wearer is still
  skin_temp_change   change in skin temperature from the patient's usual (°C): a trend, NOT body temperature
  irregular_rhythm   the watch's irregular-heart-rhythm check (ECG-capable watches)
"""
MEASURES = ["heart_rate", "spo2", "systolic_bp", "temperature", "glucose", "resp_rate", "skin_temp_change",
            "irregular_rhythm"]
_NONE = dict.fromkeys(MEASURES)

DEVICES = {
    "smartwatch":       {**_NONE, "heart_rate": 1, "spo2": 10, "resp_rate": 5, "skin_temp_change": 60,
                         "irregular_rhythm": 15},
    "fitness band":     {**_NONE, "heart_rate": 1, "spo2": 30, "resp_rate": 15, "skin_temp_change": 60},
    "hospital monitor": {**_NONE, "heart_rate": 1, "spo2": 1, "systolic_bp": 60, "temperature": 60, "glucose": 240,
                         "resp_rate": 1},
}
ADDONS = {
    "bp bracelet":    {**_NONE, "systolic_bp": 120},      # when still, so a few readings a day
    "glucose sensor": {**_NONE, "glucose": 5},
}
LABELS = {"smartwatch": "Smartwatch", "fitness band": "Fitness band", "hospital monitor": "Hospital bedside monitor",
          "bp bracelet": "BP bracelet", "glucose sensor": "Glucose sensor"}
WEARABLES = ("smartwatch", "fitness band")       # community patients: home, work, out and about


def addons_for(conditions, device):
    """The add-ons a community patient is given for their conditions (a ward monitor needs none)."""
    if device not in WEARABLES:
        return []
    kit = []
    if {"hypertension", "heart failure"} & set(conditions):
        kit.append("bp bracelet")
    if "diabetes" in conditions:
        kit.append("glucose sensor")
    return kit


def kit(device, addons=()):
    """Minutes between readings for each measurement, for a device plus its add-ons."""
    every = dict(DEVICES[device])
    for addon in addons:
        for measure, minutes in ADDONS[addon].items():
            if minutes is not None:
                every[measure] = min(minutes, every[measure] or minutes)
    return every


def parse_addons(text):
    return [a for a in (text or "").split(",") if a]


# When a watch sees a worrying value it re-checks SpO2 every minute for a while (adaptive sampling):
# battery is saved on normal days, but an emergency is confirmed within minutes.
RECHECK_MINUTES = 15
RECHECK_SPO2_BELOW = 92          # 90 for COPD patients, whose usual SpO2 is lower
RECHECK_HR_ABOVE = 120           # at rest

# Community decision (experiments/watch_model.py, thresholds chosen on validation patients):
#   watch only:            NEWS2 points of heart rate + SpO2, flag at 4
#   watch + BP bracelet:   NEWS2 points of heart rate + SpO2 + systolic BP (a reading from the last
#                          4 hours), flag at 5 - on test patients it caught 84-96% of Critical hours
#                          (watch only: 65-83%), and every flag needed attention
# Breathing rate, skin temperature and rhythm are shown to the clinician but not scored: the reference
# labels cannot validate them. Without core temperature a kit cannot confirm "Critical", so an alert
# needs two flagged readings in a row and asks the clinician to confirm.
WATCH_ALERT_SCORE = 4
BRACELET_ALERT_SCORE = 5
BRACELET_BP_FRESH_HOURS = 4
WATCH_CONFIRM_WITHIN_MINUTES = 5

# Columns a watch-only model could use (compared in experiments/watch_model.py, not deployed).
WATCH_FEATURES = ["heart_rate", "spo2", "hr_change", "spo2_change", "hr_avg_3", "spo2_avg_3"]
