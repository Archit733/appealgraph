
from pathlib import Path

import pandas as pd

FILE = Path("data/finance/amount_review_sample_v1.1.csv")

df = pd.read_csv(FILE, keep_default_na=False)

CHECKS = [
    ("claimed_inr", "check_claimed_ok"),
    ("awarded_inr", "check_awarded_ok"),
    ("disputed_inr", "check_disputed_ok"),
]

def show(value):
    return value if value != "" else "Not extracted"

def review():
    global df

    for i, row in df.iterrows():

        # Skip records already reviewed
        if all(str(row[col]).strip().upper() in ["Y", "N", "NA"]
               for _, col in CHECKS):
            continue

        print("\n" + "=" * 90)
        print(f"RECORD {i + 1}/100 | AWARD ID: {row['award_id']}")
        print("=" * 90)

        print("\nEXTRACTED AMOUNTS")
        for amount_col, check_col in CHECKS:
            print(f"{amount_col}: {show(row[amount_col])}")

        print("\nALREADY PAID:", show(row["already_paid_inr"]))
        print("INSURER OFFERED:", show(row["insurer_offered_inr"]))
        print("EX-GRATIA:", show(row["ex_gratia_inr"]))
        print("SETTLEMENT:", show(row["settlement_inr"]))
        print("AWARDED SOURCE:", show(row["awarded_source"]))
        print("REVIEW REASONS:", show(row["review_reasons"]))

        print("\n" + "-" * 90)
        print("COMPLAINT / FACTS")
        print("-" * 90)
        print(row["pre_decision_text"])

        print("\n" + "-" * 90)
        print("OMBUDSMAN RULING")
        print("-" * 90)
        print(row["post_decision_text"])

        print("\nEnter Y = correct, N = incorrect, NA = no extracted value to verify.")
        print("If an amount is blank but you find one in the text, enter NA and explain the miss.")

        for amount_col, check_col in CHECKS:
            if str(row[check_col]).strip().upper() in ["Y", "N", "NA"]:
                continue

            extracted = str(row[amount_col]).strip()

            if not extracted:
                df.at[i, check_col] = "NA"
                print(f"{check_col}: NA (no amount extracted)")
                continue

            while True:
                answer = input(f"{check_col} [{extracted}]: ").strip().upper()
                if answer in ["Y", "N", "NA"]:
                    df.at[i, check_col] = answer
                    break
                print("Enter only Y, N or NA.")

        notes = input("Notes (press Enter if none): ").strip()
        if notes:
            df.at[i, "check_notes"] = notes

        # Save after every record
        df.to_csv(FILE, index=False)
        print("\nSaved successfully.")

        if input("Continue to next record? (Y/N): ").strip().upper() == "N":
            break

    print("\nReview session finished.")
    print("Progress saved to:", FILE)

if __name__ == "__main__":
    review()
