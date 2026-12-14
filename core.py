"""Pure, deterministic, synthetic fraud evidence model. No customer data."""
import hashlib
import json
import math
import re
from copy import deepcopy
from datetime import datetime, timezone

CASES = [
    {'id':'SYN-001','amount':120,'velocity_1h':1,'new_device':False,'cross_border':False,'linked_accounts':0,'prior_disputes':0},
    {'id':'SYN-002','amount':9800,'velocity_1h':9,'new_device':True,'cross_border':True,'linked_accounts':5,'prior_disputes':2},
    {'id':'SYN-003','amount':600,'velocity_1h':4,'new_device':True,'cross_border':False,'linked_accounts':2,'prior_disputes':0},
]
CASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
COUNT_FIELDS = ("velocity_1h", "linked_accounts", "prior_disputes")
FLAG_FIELDS = ("new_device", "cross_border")
CASE_FIELDS = {"id", "amount", *COUNT_FIELDS, *FLAG_FIELDS}

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)

def sha256(obj):
    return hashlib.sha256(canonical(obj).encode('utf-8')).hexdigest()

def assess(tx):
    if not isinstance(tx, dict) or set(tx) != CASE_FIELDS:
        raise ValueError("Expected exactly the documented evidence fields")
    if not isinstance(tx["id"], str) or not CASE_ID.fullmatch(tx["id"]):
        raise ValueError("Invalid case identifier")
    amount = tx["amount"]
    if type(amount) not in (int, float) or amount < 0 or (
        type(amount) is float and not math.isfinite(amount)
    ):
        raise ValueError("Amount must be a finite nonnegative number")
    if any(type(tx[name]) is not int or tx[name] < 0 for name in COUNT_FIELDS):
        raise ValueError("Evidence counts must be nonnegative integers")
    if any(type(tx[name]) is not bool for name in FLAG_FIELDS):
        raise ValueError("Evidence flags must be booleans")
    rules=[('Large value',25,tx['amount']>=5000),('High velocity',25,tx['velocity_1h']>=6),('Moderate velocity',12,3<=tx['velocity_1h']<6),('New device',16,tx['new_device']),('Cross-border',12,tx['cross_border']),('Linked account cluster',12,tx['linked_accounts']>=3),('Prior disputes',10,tx['prior_disputes']>0)]
    hits=[{'rule':name,'points':pts} for name,pts,hit in rules if hit]
    total=min(100,sum(x['points'] for x in hits))
    return {'score':total,'band':'High' if total>=60 else 'Review' if total>=25 else 'Low','hits':hits,'sha256':sha256(tx)}

def make_report(tx,assessment,analysis=None,provider_verified=False):
    if assessment != assess(tx):
        raise ValueError("Assessment does not match evidence and current rules")
    if provider_verified and (not isinstance(analysis, str) or not analysis.strip()):
        raise ValueError("Verified provider review requires response text")
    record={'schema':'fraudshield-audit-v2','case':deepcopy(tx),'assessment':deepcopy(assessment),'ai_review':analysis if provider_verified else None,'ai_provider_verified':bool(provider_verified),'limitations':['All cases are synthetic','Score is heuristic, not a probability','No allegation or attribution is made'],'generated_utc':datetime.now(timezone.utc).isoformat()}
    record['report_sha256']=sha256(record)
    return record

def prompt_payload(tx,assessment):
    if assessment != assess(tx):
        raise ValueError("Assessment does not match evidence and current rules")
    return {'record':tx,'rule_based_assessment':assessment,'instructions':'Return concise sections: indicators, benign alternatives, investigator checks, decision limits. Base statements only on provided synthetic evidence. Do not invent facts or claim fraud.'}
