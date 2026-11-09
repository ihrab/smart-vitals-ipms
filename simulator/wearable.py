"""A simulated wearable kit for one MedLink patient, worn 24/7 (R2).

What it measures, and how often (like the real devices it stands in for):
  smartwatch   heart rate + SpO2 every minute, skin temperature every 5 minutes, movement
  CGM patch    glucose every 5 minutes (diabetic patients only)
  BP cuff      systolic/diastolic at about 08:00 and 20:00 (every 4 hours for hypertension)

Each patient has their own normal values from their conditions (e.g. COPD: SpO2 about 92%,
hypertension: higher blood pressure) and a daily routine (sleep, walking, exercise).
Deterioration episodes ramp in over 15 minutes. Problems are added on purpose to test R9:
missing values (dropout), impossible values, a frozen sensor and repeated messages.
"""
import math
import random
from dataclasses import dataclass, field
from datetime import timedelta

# How an episode changes the vitals at full strength
EPISODES = {
    "copd exacerbation": {"spo2": -9, "heart_rate": +38, "temperature": +1.6},
    "sepsis-like":       {"heart_rate": +55, "systolic_bp": -40, "temperature": +2.4, "spo2": -4},
    "hypoglycaemia":     {"glucose": -80, "heart_rate": +22},
    "fast arrhythmia":   {"heart_rate": +70, "systolic_bp": -20},
}


@dataclass
class Patient:
    pid: str
    conditions: list
    seed: int = 0
    episodes: list = field(default_factory=list)   # (start, end, kind)
    frozen: tuple = None                            # (start, end) the watch repeats one reading
    rng: random.Random = None

    def __post_init__(self):
        self.rng = random.Random(self.seed)
        c = set(self.conditions)
        self.diabetic = "diabetes" in c
        self.base = {
            "heart_rate": self.rng.gauss(72, 6) + (6 if "heart failure" in c else 0),
            "spo2": 92.5 if "copd" in c else self.rng.gauss(97, 0.6),
            "systolic_bp": self.rng.gauss(142 if "hypertension" in c else 121, 6),
            "temperature": self.rng.gauss(36.7, 0.15),
            "glucose": self.rng.gauss(135, 15) if self.diabetic else None,
        }
        self.hr_noise = 7 if "arrhythmia" in c else 3
        self.bp_hours = (0, 4, 8, 12, 16, 20) if "hypertension" in c else (8, 20)
        self.count = 0
        self._last = None

    # ---- routine ----
    def activity(self, when):
        h = when.hour + when.minute / 60
        if h < 7 or h >= 23:
            return "sleeping"
        if 18 <= h < 18.5 and self.pid in ("P007", "P011", "P002"):
            return "exercise"
        if 8 <= h < 9 or 17 <= h < 18:
            return "walking"
        return "resting"

    def strength(self, when, kind):
        """0 to 1: how far into an episode of this kind the patient is (ramps in over 15 min)."""
        best = 0.0
        for start, end, k in self.episodes:
            if k == kind and start <= when <= end:
                best = max(best, min(1.0, (when - start) / timedelta(minutes=15)))
        return best

    # ---- one minute ----
    def reading(self, when):
        self.count += 1
        r, act = self.rng, self.activity(when)
        hr = self.base["heart_rate"] + r.gauss(0, self.hr_noise)
        hr += {"sleeping": -9, "walking": 14, "exercise": 55, "resting": 0}[act]
        spo2 = min(100, self.base["spo2"] + r.gauss(0, 0.7) - (0.8 if act == "sleeping" else 0))
        values = {"heart_rate": hr, "spo2": spo2, "systolic_bp": None, "diastolic_bp": None,
                  "temperature": None, "glucose": None}
        if when.minute % 5 == 0:
            values["temperature"] = self.base["temperature"] + r.gauss(0, 0.1) + 0.2 * math.sin(when.hour / 24 * 2 * math.pi)
            if self.diabetic:
                values["glucose"] = self.base["glucose"] + r.gauss(0, 10) + (30 if 8 <= when.hour <= 9 or 13 <= when.hour <= 14 else 0)
        if when.hour in self.bp_hours and when.minute == 0:
            values["systolic_bp"] = self.base["systolic_bp"] + r.gauss(0, 7)
        for kind, change in EPISODES.items():
            s = self.strength(when, kind)
            for vital, delta in change.items():
                if s and values.get(vital) is not None:
                    values[vital] += s * delta
                elif s and vital == "systolic_bp" and when.minute % 15 == 0:
                    values["systolic_bp"] = self.base["systolic_bp"] + s * delta    # a cuff check is triggered
        if values["systolic_bp"] is not None:
            values["diastolic_bp"] = 0.6 * values["systolic_bp"] + r.gauss(4, 3)
        values["spo2"] = min(100, values["spo2"])

        # ---- real-world problems (R9) ----
        if self.frozen and self.frozen[0] <= when <= self.frozen[1] and self._last:
            values["heart_rate"], values["spo2"] = self._last
        for vital in ("heart_rate", "spo2"):
            if r.random() < 0.01:
                values[vital] = None                                   # dropout: loose strap
        if r.random() < 0.002:
            values["heart_rate"] = r.choice([0, 300])                  # impossible: sensor glitch
        if values["heart_rate"] is not None and values["spo2"] is not None:
            self._last = (values["heart_rate"], values["spo2"])

        rounded = {k: (None if v is None else round(v, 1 if k == "temperature" else 0)) for k, v in values.items()}
        return {"message_id": f"{self.pid}-{when:%Y%m%d%H%M}", "patient_id": self.pid,
                "measured_at": when.isoformat(), "activity": act, **rounded}
