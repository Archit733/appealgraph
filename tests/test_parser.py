"""Parser tests on award layouts copied from the public Ombudsman books (names replaced)."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("parse_synopses", Path(__file__).parents[1] / "scripts" / "parse_synopses.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

AHMEDABAD_ONE_LINE = """AHMEDABAD OMBUDSMAN CENTRE
Case No.11-004-0664-12
Shri A. B. Patel V/s. United India Insurance Co. Ltd.
Award dated 10th July 2012
Repudiation of Mediclaim (Group Insurance)
Complainant's wife treated for Lt. Ovarian Cyst and claimed for Rs.35,096/- was
repudiated by the Respondent under Exclusion clause No.5.4.
The policy is an unconventional Group Insurance and it does not reveal the
premium amount collected.
In view of this Respondent's decision upheld without any relief to the Complainant.
"""

CHENNAI_THREE_LINE = """Chennai Ombudsman Centre
Case No. : 11.02.1069/2006-2007
Shri. K. Kumar
Vs
The New India Assurance Co. Ltd.,
Award Dated : 31.10.2006
The complainant stated that he is covered under LIC Group Mediclaim policy with M/s
New India Assurance Co. Ltd. He was hospitalised and his claim was repudiated by
the insurer on the ground that the itching did not warrant hospitalisation and the
medicines purchased were for routine treatment. Hence they repudiated the claim.
The forum pointed out that the complainant failed to produce any documentary
evidence that his present ailment was so severe which necessitated hospitalisation.
Hence the Forum dismissed the complaint.
"""

KOCHI_HEADER_ABOVE = """Award No. IO/KOC/A/GI/0047/2017-2018
Complaint No. KOC-G-051-1718-0099
Award passed on : 16.06.2017
Mr. P Nair Vs The United India Insurance Co. Ltd.
Delay in settlement of health claim
Complainant and his family were covered under the health policy of the respondent Insurer.
His wife was admitted in the hospital due to chest pain and underwent Coronary Angiogram.
He raised claim under the policy for the reimbursement. The TPA had sought some
clarifications which were readily provided. However the claim was not settled.
Decision : pay hospital charges.
"""


def parse_one(text):
    rows = p.parse_text("test.txt", text)
    assert len(rows) == 1, f"expected 1 award, got {len(rows)}"
    return rows[0]


def test_ahmedabad_single_line_party():
    r = parse_one(AHMEDABAD_ONE_LINE)
    assert r["insurer"] == "United India Insurance"
    assert r["award_date"] == "2012-07-10"
    assert r["case_ref"] == "11-004-0664-12"
    assert r["outcome_guess"] == "DISMISSED"


def test_three_line_party_and_dated_header():
    r = parse_one(CHENNAI_THREE_LINE)
    assert r["insurer"] == "New India Assurance"
    assert r["award_date"] == "2006-10-31"
    assert r["office"] == "CHENNAI"
    assert r["reason_guess"] == "HOSP"
    assert r["outcome_guess"] == "DISMISSED"


def test_header_lines_above_party_belong_to_the_award():
    r = parse_one(KOCHI_HEADER_ABOVE)
    assert r["case_ref"] == "KOC-G-051-1718-0099"
    assert r["award_date"] == "2017-06-16"
    assert r["office"] == "KOCHI"
    assert r["outcome_guess"] == "ALLOWED"


def test_no_verdict_phrase_left_in_model_visible_text():
    for text in (AHMEDABAD_ONE_LINE, CHENNAI_THREE_LINE, KOCHI_HEADER_ABOVE):
        r = parse_one(text)
        assert not p.VERDICT.search(r["pre_decision_text"]), r["pre_decision_text"]


def test_complainant_name_redacted():
    r = parse_one(CHENNAI_THREE_LINE)
    assert "Kumar" not in r["pre_decision_text"] + r["post_decision_text"]


def test_financial_year_from_ref():
    assert p.fy_from_ref("AHD-G-048-1617-1459") == 2016
    assert p.fy_from_ref("11.02.1042/2006-2007") == 2006
    assert p.fy_from_ref("GI/230/UII/11") is None
