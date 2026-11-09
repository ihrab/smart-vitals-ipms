"""Draw the Smart Vitals architecture diagram -> docs/architecture.png"""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

out = sys.argv[1]
fig, ax = plt.subplots(figsize=(13, 6.2), dpi=160)
ax.set_xlim(0, 136); ax.set_ylim(0, 62); ax.axis("off")

INK, MUTED = "#1f2933", "#52606d"
EDGE_C, CLOUD_C, DEV_C, USER_C = "#e3f2fd", "#e8f5e9", "#fff8e1", "#f3e5f5"


def box(x, y, w, h, title, lines, fill, border):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                fc=fill, ec=border, lw=1.6))
    ax.text(x + w / 2, y + h - 2.6, title, ha="center", va="top", fontsize=10.5,
            fontweight="bold", color=INK)
    ax.text(x + w / 2, y + h - 7.2, "\n".join(lines), ha="center", va="top",
            fontsize=8.3, color=MUTED, linespacing=1.45)


def arrow(x1, y1, x2, y2, label, dy=1.6, both=False):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="<|-|>" if both else "-|>", color=INK, lw=1.4))
    ax.text((x1 + x2) / 2, (y1 + y2) / 2 + dy, label, ha="center", va="bottom",
            fontsize=7.6, color=INK, style="italic")


# layer bands
for x, w, name, c in [(1, 21, "DEVICE", "#f9a825"), (27, 22, "EDGE", "#1e88e5"),
                      (55, 62, "CLOUD  (Docker Compose)", "#43a047"), (121, 13, "USER", "#8e24aa")]:
    ax.text(x + w / 2, 60, name, ha="center", fontsize=9, fontweight="bold", color=c)

# containers boundary
ax.add_patch(FancyBboxPatch((55, 4), 62, 53, boxstyle="round,pad=0.3,rounding_size=1.5",
                            fc="none", ec="#43a047", lw=1.2, ls="--"))

box(2, 30, 19, 22, "Wearable\n(simulated)",
    ["1 reading / minute", "HR, SpO2, BP,", "temperature,", "glucose (diabetic)",
     "", "Simulator container", "adds dropouts, delays,", "glitches, duplicates"], DEV_C, "#f9a825")

box(27, 26, 22, 30, "Phone gateway",
    ["• range check", "  (impossible values)", "• de-duplicate", "• buffer when offline",
     "• urgent SpO2 rule", "  → local alarm", "", "works with no internet"], EDGE_C, "#1e88e5")

box(58, 26, 24, 30, "API service\n(FastAPI)",
    ["receive → clean →", "classify (ML model)", "→ store → alert", "",
     "• login + access check", "• one alert per episode", "• explain each alert"], CLOUD_C, "#43a047")

box(58, 6, 24, 15, "Database (SQLite)",
    ["patients · clinicians", "readings · alerts", "thresholds · audit log"], CLOUD_C, "#43a047")

box(91, 26, 24, 30, "Clinician dashboard\n(Streamlit)",
    ["• log in", "• only my patients", "• vital-sign trends", "• alerts + acknowledge",
     "• per-patient thresholds"], CLOUD_C, "#43a047")

box(91, 6, 24, 15, "Trained model\n(loaded by the API)",
    ["random forest pipeline", "(compared with logistic", "regression + baseline)"], CLOUD_C, "#43a047")

box(122, 30, 12, 22, "Clinician", ["sees and acts", "on alerts", "", "decides,", "not the model"],
    USER_C, "#8e24aa")

arrow(21.6, 41, 26.4, 41, "Bluetooth")
arrow(49.6, 41, 57.4, 41, "HTTPS (JSON)")
arrow(82.6, 41, 90.4, 41, "REST API", both=True)
arrow(70, 25.4, 70, 21.6, "", both=True)
ax.text(71.2, 23.0, "read / write", fontsize=7.6, color=INK, style="italic")
arrow(90.4, 20, 82.6, 27, "")
arrow(115.6, 41, 121.4, 41, "alerts")
ax.text(68, 0.6, "Smart Vitals IPMS – edge/cloud split. Data is simulated: no real patient data at any stage (R7).",
        ha="center", fontsize=8.5, color=MUTED)
plt.tight_layout()
plt.savefig(out, bbox_inches="tight", facecolor="white")
print("saved", out)

