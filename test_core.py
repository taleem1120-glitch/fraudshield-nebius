from core import CASES, sha256, assess, make_report, prompt_payload

def test_repeatable_hash():
    assert sha256({'a':1,'b':2}) == sha256({'b':2,'a':1})
def test_risk_ordering():
    assert assess(CASES[1])['score'] > assess(CASES[2])['score'] > assess(CASES[0])['score']
def test_no_unverified_ai_in_report():
    a=assess(CASES[0]); r=make_report(CASES[0],a,'claimed live response',False)
    assert r['ai_review'] is None and r['ai_provider_verified'] is False
def test_prompt_has_evidence():
    a=assess(CASES[1]); p=prompt_payload(CASES[1],a)
    assert p['record']['id']=='SYN-002' and p['rule_based_assessment']['sha256']==a['sha256']


def test_export_rejects_stale_or_altered_assessment():
    import pytest
    with pytest.raises(ValueError, match="does not match"):
        make_report(CASES[1], assess(CASES[0]))
    with pytest.raises(ValueError, match="does not match"):
        make_report(CASES[0], {**assess(CASES[0]), "score": 100})


def test_verified_export_requires_provider_text():
    import pytest
    with pytest.raises(ValueError, match="requires response"):
        make_report(CASES[0], assess(CASES[0]), " ", True)


def test_audit_export_snapshot_and_independent_verification():
    from copy import deepcopy
    import pytest
    from verify_audit import verify_report

    case = deepcopy(CASES[0])
    assessment = assess(case)
    report = make_report(case, assessment)
    digest = report["report_sha256"]
    case["amount"] = 99999
    assessment["score"] = 100
    assert verify_report(report, digest)["rule_assessment_reproduced"]
    with pytest.raises(ValueError, match="separately supplied"):
        verify_report(report, "0" * 64)
    report["assessment"]["score"] = 100
    with pytest.raises(ValueError, match="content"):
        verify_report(report)
    report["report_sha256"] = sha256({key: value for key, value in report.items() if key != "report_sha256"})
    with pytest.raises(ValueError, match="recomputed"):
        verify_report(report)


def test_invalid_evidence_is_rejected_instead_of_silently_changing_risk():
    import pytest

    for field, value in [
        ("id", "../not-a-case"), ("amount", float("nan")), ("amount", True),
        ("amount", -1), ("new_device", "false"), ("cross_border", 0),
        ("velocity_1h", True), ("linked_accounts", 2.5), ("prior_disputes", -1),
        ("caller_note", "unapproved field"),
    ]:
        with pytest.raises(ValueError):
            assess({**CASES[0], field: value})


def test_provider_payload_rejects_stale_assessment():
    import pytest
    with pytest.raises(ValueError, match="does not match"):
        prompt_payload(CASES[1], assess(CASES[0]))


def test_audit_verifier_only_reads_regular_files(tmp_path):
    import os
    import pytest
    from verify_audit import read_audit

    audit = tmp_path / "audit.json"
    audit.write_bytes(b"{}")
    assert read_audit(audit) == b"{}"
    with pytest.raises(ValueError, match="regular"):
        read_audit(tmp_path)
    if hasattr(os, "mkfifo"):
        fifo = tmp_path / "not-an-audit"
        os.mkfifo(fifo)
        with pytest.raises(ValueError, match="regular"):
            read_audit(fifo)
