"""Download the open datasets used to train and test the Smart Vitals model.

Both are open access, de-identified and licensed for reuse (brief, requirement 7):
  * PhysioNet/CinC Challenge 2019 (CC BY 4.0) - hourly ICU vital signs, two hospital systems (A and B)
  * eICU Collaborative Research Database Demo v2.0.1 (ODbL 1.0) - vitals, diagnoses, past history

Files go to data/raw/, which is in .gitignore: the raw data is never committed.

Run from the project folder:
    python scripts/download_data.py              # 4,000 patients from each hospital system
    python scripts/download_data.py --per-set 1000
"""
import argparse
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

S3 = "https://physionet-open.s3.amazonaws.com"
CHALLENGE = "challenge-2019/1.0.0/training"
EICU = "https://physionet.org/files/eicu-crd-demo/2.0.1/"
EICU_FILES = ["LICENSE.txt", "patient.csv.gz", "diagnosis.csv.gz", "pastHistory.csv.gz",
              "vitalPeriodic.csv.gz", "vitalAperiodic.csv.gz", "lab.csv.gz"]


def fetch(url, dest):
    """Download one file unless it is already there."""
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as r:
        dest.write_bytes(r.read())


def list_challenge_files(set_name, limit):
    """List patient files in one training set using the public S3 listing (sorted by name)."""
    keys, token = [], None
    while len(keys) < limit:
        url = f"{S3}/?list-type=2&prefix={CHALLENGE}/{set_name}/"
        if token:
            url += "&continuation-token=" + urllib.request.quote(token)
        xml = urllib.request.urlopen(url, timeout=60).read().decode()
        keys += [k for k in re.findall(r"<Key>([^<]+\.psv)</Key>", xml)]
        found = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", xml)
        if not found:
            break
        token = found.group(1)
    return keys[:limit]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-set", type=int, default=4000, help="patients per hospital system")
    args = parser.parse_args()

    print("eICU demo ...")
    for name in EICU_FILES:
        fetch(EICU + name, RAW / "eicu_demo" / name)

    for set_name in ["training_setA", "training_setB"]:
        keys = list_challenge_files(set_name, args.per_set)
        print(f"Challenge 2019 {set_name}: {len(keys)} patients ...")
        jobs = [(f"{S3}/{k}", RAW / "challenge2019" / set_name / Path(k).name) for k in keys]
        with ThreadPoolExecutor(max_workers=16) as pool:
            list(pool.map(lambda job: fetch(*job), jobs))
    fetch(f"{S3}/challenge-2019/1.0.0/LICENSE.txt", RAW / "challenge2019" / "LICENSE.txt")
    print("Done. Data is in", RAW)


if __name__ == "__main__":
    main()
