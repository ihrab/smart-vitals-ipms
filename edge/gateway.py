"""The patient's phone app: the edge of the system (R9, R11).

The wearable kit sends a reading every minute over Bluetooth. The phone:
  1. sets aside impossible values (a sensor error must not reach anyone as an alarm)
  2. drops a reading it has already seen (Bluetooth retries can deliver one twice)
  3. runs ONE urgent rule itself: SpO2 below 88% for 3 readings in a row -> the phone alarms
     the patient straight away, even with no signal, and marks the reading urgent
  4. saves battery and data: stable readings are batched and sent every 5 minutes; a reading
     with any vital scoring 3 NEWS2 points, or an urgent one, is sent at once
  5. when there is no signal, keeps everything in a buffer and sends it when the signal returns
  6. attaches the phone's location ONLY to urgent readings, never to routine ones (R7)
  6b. marks every reading it had to keep because there was no signal (buffered), so the clinician can see it
  7. spots a frozen sensor (10 identical HR + SpO2 readings) and asks for the watch to be checked
"""
from collections import deque

from src.features import impossible
from src.news2 import BANDS, points

URGENT_SPO2 = 88
URGENT_RUN = 3
BATCH_EVERY = 5
FROZEN_RUN = 10


class PhoneGateway:
    def __init__(self, send, location=None, batch_every=BATCH_EVERY):
        self.send = send                     # function(list of readings) -> True if delivered
        self.location = location or (lambda: None)
        self.batch_every = batch_every
        self.online = True
        self.buffer = []
        self.seen = set()
        self.recent_spo2 = deque(maxlen=URGENT_RUN)
        self.recent_pairs = deque(maxlen=FROZEN_RUN)
        self.frozen_reported = False
        self.alarming = False
        self.local_alarms = []               # what the patient's phone showed
        self.stats = {"readings": 0, "sensor_errors": 0, "duplicates": 0, "messages_sent": 0,
                      "sent_immediately": 0, "buffered_offline_max": 0}

    # ---- one reading from the wearable ----
    def receive(self, reading):
        if reading["message_id"] in self.seen:
            self.stats["duplicates"] += 1
            return
        self.seen.add(reading["message_id"])
        self.stats["readings"] += 1
        reading = dict(reading)
        for vital in BANDS:
            if vital in reading and impossible(vital, reading[vital]):
                reading[vital] = None
                self.stats["sensor_errors"] += 1

        urgent = self._urgent_rule(reading) or self._frozen_rule(reading)
        if urgent:
            self.local_alarms.append((reading["measured_at"], urgent))
            reading.update(edge_alert=True, edge_reason=urgent, location=self.location())
        if not self.online:
            reading["buffered"] = True           # kept on the phone: no signal when it was measured
        self.buffer.append(reading)

        if urgent or self._any_red(reading) or len(self.buffer) >= self.batch_every:
            if urgent or self._any_red(reading):
                self.stats["sent_immediately"] += 1
            self.flush()

    def _urgent_rule(self, reading):
        spo2 = reading.get("spo2")
        self.recent_spo2.append(spo2)
        values = [v for v in self.recent_spo2 if v is not None]
        low = len(values) == URGENT_RUN and all(v < URGENT_SPO2 for v in values)
        if spo2 is not None and spo2 >= URGENT_SPO2:
            self.alarming = False                      # recovered: the next fall is a new episode
        if low and not self.alarming:
            self.alarming = True                       # alarm once per episode, not every minute
            return f"SpO2 below {URGENT_SPO2}% for {URGENT_RUN} readings in a row"
        return None

    def _frozen_rule(self, reading):
        """A working sensor never repeats exactly the same HR and SpO2 ten times (Week 6)."""
        pair = (reading.get("heart_rate"), reading.get("spo2"))
        self.recent_pairs.append(pair)
        frozen = len(self.recent_pairs) == FROZEN_RUN and len(set(self.recent_pairs)) == 1 and None not in pair
        if frozen and not self.frozen_reported:
            self.frozen_reported = True
            return f"sensor appears frozen: {FROZEN_RUN} identical readings - check the watch"
        if not frozen:
            self.frozen_reported = False
        return None

    @staticmethod
    def _any_red(reading):
        return any(reading.get(v) is not None and points([reading[v]], v)[0] == 3 for v in BANDS)

    # ---- the network ----
    def set_online(self, online):
        back = online and not self.online
        self.online = online
        if back:                                   # signal has just returned: send what was kept
            self.flush()

    def flush(self):
        if not self.buffer:
            return
        if not self.online:
            self.stats["buffered_offline_max"] = max(self.stats["buffered_offline_max"], len(self.buffer))
            return
        if self.send(list(self.buffer)):
            self.stats["messages_sent"] += 1
            self.buffer.clear()
