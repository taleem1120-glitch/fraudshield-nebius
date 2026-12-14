"""Verify an exported FraudShield audit against its evidence and an optional trusted digest."""
import argparse
import hmac
import json
import os
from pathlib import Path
import re
import stat

from core import assess, sha256

MAX_AUDIT_BYTES = 256 * 1024
DIGEST = re.compile(r"[0-9a-f]{64}")


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate JSON field")
        obj[key] = value
    return obj


def read_audit(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_AUDIT_BYTES:
        raise ValueError("Expected a regular audit file within the size limit")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)

    def identity(info):
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or identity(opened) != identity(before):
            raise ValueError("Audit changed before it could be read")
        raw = stream.read(MAX_AUDIT_BYTES + 1)
        if len(raw) != opened.st_size or identity(os.fstat(stream.fileno())) != identity(opened):
            raise ValueError("Audit changed while being read")
        if identity(path.lstat()) != identity(opened):
            raise ValueError("Audit path changed while being read")
    return raw


def verify_report(report, expected_digest=None):
    if not isinstance(report, dict) or report.get("schema") != "fraudshield-audit-v2":
        raise ValueError("Unsupported audit schema")
    digest = report.get("report_sha256")
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
        raise ValueError("Missing or malformed audit digest")
    if expected_digest is not None and (
        not DIGEST.fullmatch(expected_digest) or not hmac.compare_digest(digest, expected_digest)
    ):
        raise ValueError("Audit digest differs from the separately supplied digest")
    body = {key: value for key, value in report.items() if key != "report_sha256"}
    if not hmac.compare_digest(sha256(body), digest):
        raise ValueError("Audit content differs from its digest")
    case, assessment = report.get("case"), report.get("assessment")
    if not isinstance(case, dict) or assessment != assess(case):
        raise ValueError("Assessment differs from recomputed evidence rules")
    review = report.get("ai_review")
    verified = report.get("ai_provider_verified")
    if (type(verified) is not bool or
            (verified and (not isinstance(review, str) or not review.strip())) or
            (not verified and review is not None)):
        raise ValueError("Inconsistent provider review status")
    return {
        "audit_sha256": digest,
        "rule_assessment_reproduced": True,
        "matched_separately_supplied_digest": expected_digest is not None,
        "provider_review_independently_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()
    try:
        raw = read_audit(args.audit)
        result = verify_report(json.loads(raw, object_pairs_hook=unique_object), args.expected_sha256)
    except (OSError, TypeError, ValueError, KeyError, RecursionError) as error:
        parser.exit(1, f"Audit verification rejected ({type(error).__name__}).\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
