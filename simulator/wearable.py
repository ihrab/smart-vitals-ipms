"""A simulated device kit for one MedLink patient, worn 24/7 (R2).

Most patients are in the community - at home, at work, commuting - wearing a smartwatch or a fitness
band (src/devices.py): heart rate every minute, SpO2 every 10 or 30 minutes to save battery, breathing
rate while still, a skin-temperature trend and (smartwatch) an irregular-rhythm check. Patients with
high blood pressure or heart failure also wear a BP bracelet (a reading every 2 hours, only while still);
diabetic patients wear a glucose sensor (every 5 minutes). If a watch sees a worrying value it re-checks
SpO2 every minute for 15 minutes (adaptive sampling). The watch is taken off for half an hour each
morning to charge. Hospital ward patients are on a bedside monitor with every vital sign (blood pressure
and temperature hourly, glucose 4-hourly for diabetic patients). A patient with arrhythmia has a short,
mild episode of irregular rhythm each afternoon: something to review, not an emergency.

The patient's body is simulated in full either way (an emergency still changes their blood pressure),
but the device only reports what it can measure.

Each patient has their own normal values from their conditions (e.g. COPD: SpO2 about 92%,
hypertension: higher blood pressure) and a daily routine: a worker sleeps, commutes, works and may
exercise; a retired patient sleeps, rests and goes for walks; an inpatient stays on the ward.
Deterioration episodes ramp in over 15 minutes. Problems are added on purpose to test R9:
missing values (more when moving, for a watch), impossible values, a frozen sensor and repeated messages.
"""
import math
import random
from dataclasses import dataclass, field
from datetime import timedelta

from src.devices import RECHECK_HR_ABOVE, RECHECK_MINUTES, RECHECK_SPO2_BELOW, WEARABLES, kit

# How an episode changes the vitals at full strength
EPISODES = {
    "copd exacerbation": {"spo2": -9, "heart_rate": +38, "temperature": +1.6, "resp_rate": +9},
    "sepsis-like":       {"heart_rate": +60, "systolic_bp": -50, "temperature": +2.6, "spo2": -5, "resp_rate": +10},
    "hypoglycaemia":     {"glucose": -80, "heart_rate": +22, "resp_rate": +2},
    "fast arrhythmia":   {"heart_rate": +70, "systolic_bp": -20},
}
EXERCISERS = ("P002", "P004", "P010")
HR_BY_ACTIVITY = {"sleeping": -9, "resting": 0, "working": 4, "walking": 14, "exercise": 55}
RR_BY_ACTIVITY = {"sleeping": -2, "resting": 0, "working": 1, "walking": 5, "exercise": 14}
STILL = ("sleeping", "resting", "working")           # breathing rate and the BP bracelet need the wearer still
MEASURED = ("heart_rate", "spo2", "systolic_bp", "temperature", "glucose", "resp_rate", "skin_temp_change")


@dataclass
class Patient:
    pid: str
    conditions: list
    seed: int = 0
    device: str = "hospital monitor"
    routine: str = "inpatient"                      # worker / retired / inpatient
    addons: tuple = ()                              # e.g. ("bp bracelet", "glucose sensor")
    episodes: list = field(default_factory=list)   # (start, end, kind) or (start, end, kind, ramp-in time)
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
            "resp_rate": 19 if "copd" in c else 18 if "heart failure" in c else self.rng.gauss(15, 1.2),
        }
        self.arrhythmia = "arrhythmia" in c
        self.hr_noise = 7 if self.arrhythmia else 3
        self.every = kit(self.device, self.addons)
        self.watch = self.device in WEARABLES
        self.recheck_below = 90 if "copd" in c else RECHECK_SPO2_BELOW
        self.recheck_until = None
        self._last = None

    # ---- routine ----
    def activity(self, when):
        h = when.hour + when.minute / 60
        weekday = when.weekday() < 5
        if self.routine == "inpatient":
            return "sleeping" if h < 7 or h >= 22 else "resting"
        if h < 7 or h >= 23:
            return "sleeping"
        if self.routine == "worker":
            if weekday and (8 <= h < 9 or 17.5 <= h < 18.5):
                return "walking"                       # commuting
            if weekday and 9 <= h < 17.5:
                return "working"
            if 19 <= h < 19.5 and self.pid in EXERCISERS:
                return "exercise"
            return "resting"
        return "walking" if 10 <= h < 11 or 15 <= h < 15.5 else "resting"     # retired

    def charging(self, when):
        """A smartwatch comes off for half an hour each morning to charge: nothing is measured."""
        return self.device == "smartwatch" and when.hour == 7 and when.minute < 30

    def strength(self, when, kind):
        """0 to 1: how far into an episode of this kind the patient is (ramps in over 15 min unless set)."""
        best = 0.0
        for start, end, k, *ramp in self.episodes:
            if k == kind and start <= when <= end:
                best = max(best, min(1.0, (when - start) / (ramp[0] if ramp else timedelta(minutes=15))))
        return best

    def irregular(self, when):
        """Arrhythmia: a short, mild episode of irregular rhythm each afternoon (13:00-13:45)."""
        return self.arrhythmia and when.hour == 13 and when.minute < 45

    def _due(self, vital, when):
        """Does the device kit measure this vital sign at this minute?"""
        every = self.every[vital]
        if every is None:
            return False
        if vital == "spo2" and self.recheck_until and when <= self.recheck_until:
            return True                                # adaptive re-check: every minute for a while
        return (when.hour * 60 + when.minute) % every == 0

    # ---- one minute ----
    def body(self, when):
        """The patient's true vital signs this minute (whatever the device can see)."""
        r, act = self.rng, self.activity(when)
        daily = math.sin(when.hour / 24 * 2 * math.pi)
        values = {"heart_rate": self.base["heart_rate"] + r.gauss(0, self.hr_noise) + HR_BY_ACTIVITY[act]
                                + (18 if self.irregular(when) else 0),
                  "spo2": self.base["spo2"] + r.gauss(0, 0.7) - (0.8 if act == "sleeping" else 0),
                  "systolic_bp": self.base["systolic_bp"] + r.gauss(0, 7),
                  "temperature": self.base["temperature"] + r.gauss(0, 0.1) + 0.2 * daily,
                  "glucose": (self.base["glucose"] + r.gauss(0, 10) + (30 if 8 <= when.hour <= 9 or 13 <= when.hour <= 14 else 0)
                              if self.diabetic else None),
                  "resp_rate": self.base["resp_rate"] + r.gauss(0, 1) + RR_BY_ACTIVITY[act]}
        for kind, change in EPISODES.items():
            s = self.strength(when, kind)
            for vital, delta in change.items():
                if s and values.get(vital) is not None:
                    values[vital] += s * delta
        values["spo2"] = min(100, values["spo2"])
        # skin temperature follows body temperature (damped) around the patient's own usual
        values["skin_temp_change"] = 0.6 * (values["temperature"] - self.base["temperature"]) + r.gauss(0, 0.1)
        return values, act

    def reading(self, when):
        """What the device sends this minute, or None while a watch is off charging."""
        if self.charging(when):
            return None
        true, act = self.body(when)
        r = self.rng
        values = {v: None for v in MEASURED + ("diastolic_bp",)}
        ill = any(self.strength(when, k) for k in EPISODES)
        for vital in MEASURED:
            if self._due(vital, when) or (vital == "systolic_bp" and ill and not self.watch and when.minute % 15 == 0):
                values[vital] = true[vital]                     # (a bedside monitor checks BP more often when ill)
        if self.watch and act not in STILL:                     # breathing rate and the bracelet need stillness
            values["resp_rate"] = values["systolic_bp"] = None
        if values["systolic_bp"] is not None:
            values["diastolic_bp"] = 0.6 * values["systolic_bp"] + r.gauss(4, 3)
        rhythm = self.irregular(when) if self._due("irregular_rhythm", when) else None

        # adaptive re-check: a worrying value makes the watch measure SpO2 every minute for a while
        if self.watch:
            low_spo2 = values["spo2"] is not None and values["spo2"] < self.recheck_below
            fast_hr = values["heart_rate"] > RECHECK_HR_ABOVE and act in ("sleeping", "resting", "working")
            if low_spo2 or fast_hr:
                self.recheck_until = when + timedelta(minutes=RECHECK_MINUTES)

        # ---- real-world problems (R9) ----
        if self.frozen and self.frozen[0] <= when <= self.frozen[1] and self._last:
            values["heart_rate"], values["spo2"] = self._last
        moving = act in ("walking", "exercise")
        for vital in ("heart_rate", "spo2"):
            if values[vital] is not None and r.random() < (0.08 if self.watch and moving else 0.01):
                values[vital] = None                                   # dropout: loose strap, motion
        if r.random() < 0.002:
            values["heart_rate"] = r.choice([0, 300])                  # impossible: sensor glitch
        if values["heart_rate"] is not None and values["spo2"] is not None:
            self._last = (values["heart_rate"], values["spo2"])

        rounded = {k: (None if v is None else round(v, 1 if k in ("temperature", "skin_temp_change") else 0))
                   for k, v in values.items()}
        return {"message_id": f"{self.pid}-{when:%Y%m%d%H%M}", "patient_id": self.pid,
                "measured_at": when.isoformat(), "activity": act, **rounded, "irregular_rhythm": rhythm}
