"""Writes notebooks/02_model_comparison.ipynb (kept as code so the notebook is easy to review and rebuild).

    python notebooks/build_02.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/02_model_comparison.ipynb
"""
from pathlib import Path

import nbformat as nbf

cells = []
md = lambda s: cells.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: cells.append(nbf.v4.new_code_cell(s.strip()))

md("""
# 02 · Comparing models (Output 1 and Output 4)

Notebook 01 showed the problem: a random forest scored 99.4% accuracy but found only **47% of Critical readings** on unseen
patients. This notebook compares four approaches fairly and chooses the model the API will use.

**Data:** PhysioNet/CinC Challenge 2019 (CC BY 4.0), labelled with our NEWS2-based rule (`src/news2.py`) by
`scripts/build_dataset.py`. Hospital system **A** is used for training and testing on *unseen patients*; hospital
system **B** is never used for training: it tests whether the model works in a *different hospital*.

**Fair comparison rules**
1. Split by **patient**, never by row (readings from one person look alike).
2. Any setting is chosen on a **validation** set carved from the training patients, never on the test set.
3. Judge on **recall for Critical** first (a missed Critical is a missed alert), then false alarms, then F1.
""")

code("""
import sys, json, time
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

import numpy as np, pandas as pd, matplotlib.pyplot as plt, joblib
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, f1_score, precision_score, recall_score,
                             confusion_matrix, ConfusionMatrixDisplay)
from src.data_prep import FEATURES

ORDER = ["Normal", "Warning", "Critical"]
FIG = ROOT / "docs" / "results" / "figures"; FIG.mkdir(parents=True, exist_ok=True)
pd.set_option("display.width", 140)

data = pd.read_csv(ROOT / "data" / "processed" / "challenge_labelled.csv.gz")
A, B = data[data.hospital == "A"], data[data.hospital == "B"]
print(f"Hospital A: {len(A):,} readings, {A.patient_id.nunique():,} patients")
print(f"Hospital B: {len(B):,} readings, {B.patient_id.nunique():,} patients (external test only)")
""")

md("## 1 · Split: train, validation and test patients")
code("""
def split_patients(table, share, seed):
    learn, keep = next(GroupShuffleSplit(1, test_size=share, random_state=seed).split(table, groups=table.patient_id))
    return table.iloc[learn], table.iloc[keep]

train_all, test_A = split_patients(A, 0.2, 42)      # 20% of hospital A patients never seen
train, valid = split_patients(train_all, 0.2, 7)     # 20% of the rest to choose settings
for name, part in [("train", train), ("validation", valid), ("test A (unseen patients)", test_A), ("test B (other hospital)", B)]:
    print(f"{name:<26} {part.patient_id.nunique():>5} patients {len(part):>8,} readings  Critical {(part.status == 'Critical').mean():.2%}")
assert not set(train.patient_id) & set(test_A.patient_id), "a patient is in both train and test"
""")

md("""
## 2 · Four approaches
| Approach | Why include it |
|---|---|
| Baseline: always the most common label | The answer to beat: no learning at all |
| Logistic regression | Simple, fast, easy to explain (straight-line boundaries) |
| Random forest | Combines conditions (too high **or** too low); the starter's first model |
| Gradient boosting (HistGradientBoosting) | Builds trees one after another, each fixing the last one's mistakes; handles missing values itself |
""")
code("""
def scores(y, p):
    normal = (y == "Normal")
    return {"accuracy": accuracy_score(y, p), "balanced accuracy": balanced_accuracy_score(y, p),
            "F1 (macro)": f1_score(y, p, average="macro", zero_division=0),
            "recall: Critical": recall_score(y, p, labels=["Critical"], average="macro", zero_division=0),
            "precision: Critical": precision_score(y, p, labels=["Critical"], average="macro", zero_division=0),
            "false Critical per 100 Normal": 100 * ((p == "Critical") & normal).sum() / normal.sum()}

models = {
    "baseline": DummyClassifier(strategy="most_frequent"),
    "logistic regression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                         LogisticRegression(max_iter=3000, class_weight="balanced")),
    "random forest": make_pipeline(SimpleImputer(strategy="median"),
                                   RandomForestClassifier(n_estimators=200, class_weight="balanced_subsample",
                                                          min_samples_leaf=3, random_state=42, n_jobs=-1)),
    "gradient boosting": HistGradientBoostingClassifier(class_weight="balanced", max_iter=300, random_state=42),
}
facts, results = {}, {}
for name, m in models.items():
    t = time.time(); m.fit(train[FEATURES], train.status); fit_s = time.time() - t
    t = time.time(); m.predict(test_A[FEATURES].iloc[:1000]); ms = (time.time() - t)
    path = ROOT / "models" / "tmp.joblib"; joblib.dump(m, path, compress=3); size = path.stat().st_size / 1e6; path.unlink()
    facts[name] = {"train time (s)": round(fit_s, 1), "ms per 1,000 readings": round(1000 * ms, 1), "size (MB)": round(size, 2)}
    for where, part in [("A", test_A), ("B", B)]:
        results[(name, where)] = scores(part.status, m.predict(part[FEATURES]))

table = pd.DataFrame(results).T.round(3)
print("Default settings, unseen patients (A) and other hospital (B):")
print(table.to_string())
print()
print(pd.DataFrame(facts).T.to_string())
""")

md("""
**Reading the table.** The baseline is ~91% accurate yet finds **no** Critical readings: accuracy is useless here.
Logistic regression finds more Critical readings than the forest, but raises many false alarms. The random forest is
very precise but misses many Critical readings. Gradient boosting gives the best balance before any tuning.
""")

md("""
## 3 · Choosing the alert threshold (safety vs alarm fatigue)
A model gives a **probability** for each label. By default it picks the most likely label. For patient safety we can
instead raise a Critical alert whenever P(Critical) is above a lower threshold: more Critical readings are caught,
but there are more false alarms. The threshold is chosen on the **validation** patients, then frozen.
""")
code("""
gb = models["gradient boosting"]
crit = list(gb.classes_).index("Critical")

def predict_with(model, X, threshold):
    proba = model.predict_proba(X)
    labels = np.array(model.classes_)[proba.argmax(1)]
    return np.where(proba[:, crit] >= threshold, "Critical", labels)

rows = []
for th in [0.5, 0.4, 0.3, 0.25, 0.2, 0.15, 0.1, 0.05]:
    s = scores(valid.status, predict_with(gb, valid[FEATURES], th))
    rows.append({"threshold": th, **{k: round(v, 3) for k, v in s.items() if k != "accuracy"}})
sweep = pd.DataFrame(rows)
print(sweep.to_string(index=False))

ok = sweep[sweep["recall: Critical"] >= 0.90]
THRESHOLD = float(ok.threshold.max()) if len(ok) else 0.1     # the highest threshold that meets the target
print(f"\\nChosen on validation patients: P(Critical) >= {THRESHOLD}")

fig, ax = plt.subplots(figsize=(6.5, 3.6))
ax.plot(sweep.threshold, sweep["recall: Critical"], "o-", label="recall: Critical (safety)")
ax.plot(sweep.threshold, sweep["precision: Critical"], "s-", label="precision: Critical (fewer false alarms)")
ax.axhline(0.9, ls="--", c="grey", lw=1); ax.axvline(THRESHOLD, ls=":", c="red", lw=1)
ax.set_xlabel("alert threshold for P(Critical)"); ax.set_ylabel("score"); ax.set_ylim(0, 1.02); ax.invert_xaxis()
ax.set_title("Lower threshold: more Critical caught, more false alarms"); ax.legend(loc="lower left", fontsize=8)
plt.tight_layout(); plt.savefig(FIG / "threshold_tradeoff.png", dpi=150); plt.show()
""")

md("## 4 · Final test: unseen patients and a different hospital")
code("""
final = {}
for where, part in [("A: unseen patients", test_A), ("B: other hospital", B)]:
    final[("gradient boosting, default", where)] = scores(part.status, gb.predict(part[FEATURES]))
    final[(f"gradient boosting, threshold {THRESHOLD}", where)] = scores(part.status, predict_with(gb, part[FEATURES], THRESHOLD))
final_table = pd.DataFrame(final).T.round(3)
print(final_table.to_string())

fig, axes = plt.subplots(1, 2, figsize=(10, 4))
for ax, (where, part) in zip(axes, [("A: unseen patients", test_A), ("B: other hospital", B)]):
    ConfusionMatrixDisplay.from_predictions(part.status, predict_with(gb, part[FEATURES], THRESHOLD), labels=ORDER,
                                            ax=ax, cmap="Blues", colorbar=False)
    ax.set_title(where)
plt.suptitle(f"Chosen model: gradient boosting, Critical threshold {THRESHOLD}")
plt.tight_layout(); plt.savefig(FIG / "confusion_matrices.png", dpi=150); plt.show()
""")

md("## 5 · Is it fair? Results by age and sex (hospital A test patients)")
code("""
test_pred = test_A.assign(pred=predict_with(gb, test_A[FEATURES], THRESHOLD))
test_pred["age group"] = np.where(test_pred.age >= 65, "65 and over", "under 65")
test_pred["sex"] = test_pred.gender.map({0: "female", 1: "male"})
groups = []
for col in ["age group", "sex"]:
    for value, part in test_pred.groupby(col):
        s = scores(part.status, part.pred)
        groups.append({"group": f"{col}: {value}", "readings": len(part), "Critical readings": int((part.status == "Critical").sum()),
                       "recall: Critical": round(s["recall: Critical"], 3), "false Critical per 100 Normal": round(s["false Critical per 100 Normal"], 2)})
fairness = pd.DataFrame(groups)
print(fairness.to_string(index=False))
""")

md("""
## 6 · Does it warn before real deterioration? (sepsis check)
Our labels come from a rule, so a model can look perfect by re-learning the rule. The Challenge data also records
which patients **really developed sepsis** (a clinical outcome we did not make up). If the model is useful, patients who
developed sepsis should receive more Critical alerts, and earlier.
""")
code("""
def first_hour(part, mask):
    hours = part.loc[mask, "hour"]
    return hours.min() if len(hours) else np.nan

rows = []
for pid, part in test_pred.groupby("patient_id"):
    sepsis_hour = first_hour(part, part.sepsis == 1)          # the Challenge marks sepsis 6 h before clinical onset
    alert_hour = first_hour(part, part.pred == "Critical")
    rows.append({"sepsis": not np.isnan(sepsis_hour), "alerted": not np.isnan(alert_hour),
                 "hours before sepsis label": sepsis_hour - alert_hour if not np.isnan(sepsis_hour) and not np.isnan(alert_hour) else np.nan})
pat = pd.DataFrame(rows)
summary = pat.groupby("sepsis").alerted.mean().rename({True: "developed sepsis", False: "no sepsis"})
print("Share of patients with at least one Critical alert:")
print((100 * summary).round(1).astype(str) + " %")
early = pat.loc[pat.sepsis & pat.alerted, "hours before sepsis label"]
print(f"\\nSepsis patients alerted: median {early.median():.0f} h between first Critical alert and the sepsis label "
      f"(positive = alert came first); {(early > 0).mean():.0%} were alerted before the label.")
""")

md("## 7 · Why does it decide? (which vital signs matter)")
code("""
sample = test_A.sample(5000, random_state=1)
imp = permutation_importance(gb, sample[FEATURES], sample.status, n_repeats=3, random_state=1,
                             scoring="balanced_accuracy", n_jobs=-1)
importance = pd.Series(imp.importances_mean, index=FEATURES).sort_values()
fig, ax = plt.subplots(figsize=(6, 4))
importance.plot.barh(ax=ax, color="#43a047")
ax.set_xlabel("drop in balanced accuracy when this column is shuffled"); ax.set_title("What the model relies on")
plt.tight_layout(); plt.savefig(FIG / "feature_importance.png", dpi=150); plt.show()
print(importance.sort_values(ascending=False).round(3).to_string())
""")

md("## 8 · Save the chosen model for the API")
code("""
MODEL = ROOT / "models" / "smart_vitals_model.joblib"
joblib.dump(gb, MODEL, compress=3)
a = final_table.loc[(f"gradient boosting, threshold {THRESHOLD}", "A: unseen patients")]
b = final_table.loc[(f"gradient boosting, threshold {THRESHOLD}", "B: other hospital")]
example = test_A[FEATURES].iloc[0]
info = {"model": "HistGradientBoostingClassifier (class_weight=balanced, 300 iterations)",
        "labels": [str(c) for c in gb.classes_], "features": FEATURES, "critical_threshold": THRESHOLD,
        "trained_on": "PhysioNet/CinC Challenge 2019, hospital A training patients (CC BY 4.0)",
        "example_row": {k: (None if pd.isna(v) else float(v)) for k, v in example.items()},
        "test_unseen_patients": {k: round(float(v), 3) for k, v in a.items()},
        "test_other_hospital": {k: round(float(v), 3) for k, v in b.items()}}
(ROOT / "models" / "smart_vitals_model.json").write_text(json.dumps(info, indent=2))
print(f"Saved {MODEL.name} ({MODEL.stat().st_size / 1e6:.1f} MB) and smart_vitals_model.json")
""")

md("## 9 · Write the results down (evidence for the report)")
code("""
from datetime import date
lines = [f"# Model comparison ({date.today():%d %b %Y})", "",
         "Data: PhysioNet/CinC Challenge 2019 (CC BY 4.0), labelled with the NEWS2-based rule. "
         f"Train {train.patient_id.nunique()} / validation {valid.patient_id.nunique()} / test {test_A.patient_id.nunique()} patients "
         f"(hospital A); external test: {B.patient_id.nunique()} patients (hospital B).", "",
         "## Default settings", "", table.to_markdown() if hasattr(table, "to_markdown") else table.to_string(), "",
         "## Size and speed", "", pd.DataFrame(facts).T.to_string(), "",
         f"## Chosen model: gradient boosting, Critical threshold {THRESHOLD} (chosen on validation patients)", "",
         final_table.to_string(), "", "## Fairness (hospital A test patients)", "", fairness.to_string(index=False), "",
         "## Sepsis check (hospital A test patients)", "",
         f"Patients with at least one Critical alert: developed sepsis {summary.get('developed sepsis', float('nan')):.1%}, "
         f"no sepsis {summary.get('no sepsis', float('nan')):.1%}. Median hours from first Critical alert to sepsis label: {early.median():.0f}.", "",
         "Figures: `figures/threshold_tradeoff.png`, `figures/confusion_matrices.png`, `figures/feature_importance.png`."]
(ROOT / "docs" / "results" / "model_comparison.md").write_text("\\n".join(lines) + "\\n")
print("Written docs/results/model_comparison.md")
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
out = Path(__file__).with_name("02_model_comparison.ipynb")
nbf.write(nb, out)
print("wrote", out)
