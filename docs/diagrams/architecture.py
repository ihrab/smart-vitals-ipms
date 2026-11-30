"""Draw the Smart Vitals architecture diagram.

Run from the project folder:  python docs/diagrams/architecture.py docs/architecture.png
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

out = sys.argv[1] if len(sys.argv) > 1 else "docs/architecture.png"
fig, ax = plt.subplots(figsize=(14, 7.6), dpi=160)
ax.set_xlim(0, 140); ax.set_ylim(0, 76); ax.axis("off")

INK, MUTED = "#1f2933", "#52606d"
DEV, EDGE, CLOUD, USER, TRAIN = "#f9a825", "#1e88e5", "#43a047", "#8e24aa", "#6d4c41"


def box(x, y, w, h, title, lines, border, fill):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                fc=fill, ec=border, lw=1.6))
    ax.text(x + w / 2, y + h - 2.4, title, ha="center", va="top", fontsize=10.2,
            fontweight="bold", color=INK)
    ax.text(x + w / 2, y + h - 7.4, "\n".join(lines), ha="center", va="top",
            fontsize=8.1, color=MUTED, linespacing=1.45)


def arrow(x1, y1, x2, y2, label="", both=False, dx=0, dy=1.4, style="-"):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="<|-|>" if both else "-|>", color=INK, lw=1.4, ls=style))
    if label:
        ax.text((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, label, ha="center", va="bottom",
                fontsize=7.6, color=INK, style="italic")


# layer headings
for x, w, name, c in [(1, 22, "DEVICE  (worn 24/7)", DEV), (27, 24, "EDGE  (carried everywhere)", EDGE),
                      (56, 64, "CLOUD  (Docker Compose)", CLOUD), (124, 15, "USER", USER)]:
    ax.text(x + w / 2, 74, name, ha="center", fontsize=9, fontweight="bold", color=c)

ax.add_patch(FancyBboxPatch((56, 22), 64, 49, boxstyle="round,pad=0.3,rounding_size=1.5",
                            fc="none", ec=CLOUD, lw=1.2, ls="--"))

box(1.5, 38, 21.5, 31, "Wearable kit\n(simulated)",
    ["Watch/band: HR (1 min),", "SpO2 (10–30 min), breathing,", "skin temp, rhythm", "",
     "BP bracelet (high BP,", "heart failure): ~4× a day", "", "Glucose sensor (diabetes):", "every 5 min"], DEV, "#fff8e1")

box(27.5, 34, 23.5, 35, "Phone app gateway",
    ["• range check, de-duplicate", "• buffer when no signal", "• urgent SpO2 rule →",
     "  alarm even offline", "• batch 5, urgent at once", "• own device key", "  (own patient only)", "• location only if urgent"],
    EDGE, "#e3f2fd")

box(59, 40, 25, 29, "API service\n(FastAPI)",
    ["contract check → store →", "model (ward) or kit score", "+ safety net → alert", "",
     "• login + own patients only", "• one alert per episode", "• explain each alert"], CLOUD, "#e8f5e9")

box(92, 40, 25, 29, "Doctor's portal\n(nginx container)",
    ["• triage board", "• patient timeline", "• alerts + acknowledge", "• own limits (with reason)",
     "• accuracy, audit log", "• no database access"], CLOUD, "#e8f5e9")

box(59, 24, 25, 12.5, "Database (SQLite)",
    ["patients · clinicians · readings", "alerts · thresholds · audit log"], CLOUD, "#e8f5e9")

box(92, 24, 25, 12.5, "Trained model",
    ["SHA-256 checked before", "loading (tamper-proof)"], CLOUD, "#e8f5e9")

box(124.5, 40, 14, 25, "Clinician", ["sees and acts", "on alerts", "", "decides,", "not the model"],
    USER, "#f3e5f5")

box(1.5, 2, 115.5, 16, "Offline model training  (not part of the live system)",
    ["Open, de-identified datasets: PhysioNet Challenge 2019 (8,000 ICU patients, CC BY 4.0) + eICU Demo (2,520 stays, ODbL)",
     "→ NEWS2-based labels (Normal / Warning / Critical) → train and compare models, tested on unseen patients and another hospital",
     "→ saved model.  Raw data never leaves data/raw/ and is not committed to GitHub."], TRAIN, "#efebe9")

arrow(23.4, 53, 27.1, 53, "Bluetooth\nLE", dy=1.0)
arrow(51.4, 53, 58.6, 53, "HTTPS (JSON)\n4G / 5G / Wi-Fi", dy=1.0)
arrow(84.4, 53, 91.6, 53, "REST API", both=True)
arrow(71.5, 39.6, 71.5, 36.9, both=True)
arrow(91.6, 33, 84.4, 41)
arrow(117.4, 53, 124.1, 53, "alerts")
arrow(104.5, 18.4, 104.5, 23.6, "", style="--")
ax.text(106, 20.2, "saved model", fontsize=7.4, color=INK, style="italic")

plt.tight_layout()
plt.savefig(out, bbox_inches="tight", facecolor="white")
print("saved", out)
