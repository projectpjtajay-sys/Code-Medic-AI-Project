"""
Minimal SARIF 2.1.0 JSON for GitHub Security / IDE import.

See https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html
"""

from __future__ import annotations

from app.schemas.analysis import AnalyzeCodeResponse, AnalyzeGitHubResponse, BugReport


def _level(severity: str) -> str:
    s = (severity or "").lower()
    if "critical" in s or "high" in s or "error" in s:
        return "error"
    if "medium" in s or "warn" in s:
        return "warning"
    return "note"


def _result(uri: str, b: BugReport, rule_index: int) -> dict:
    pl: dict = {"artifactLocation": {"uri": uri}}
    if b.line is not None:
        pl["region"] = {"startLine": b.line}
    rid = b.rule_id or f"codemedic/{b.category}"
    return {
        "ruleId": rid,
        "ruleIndex": rule_index,
        "level": _level(b.severity),
        "message": {"text": b.description},
        "locations": [{"physicalLocation": pl}],
    }


def _rules_for_bugs(bugs: list[BugReport]) -> tuple[list[dict], dict[str, int]]:
    rules: list[dict] = []
    index_by_id: dict[str, int] = {}
    for b in bugs:
        rid = b.rule_id or f"codemedic/{b.category}"
        if rid in index_by_id:
            continue
        index_by_id[rid] = len(rules)
        rules.append(
            {
                "id": rid,
                "name": rid.split("/")[-1].replace("-", " "),
                "shortDescription": {"text": f"CodeMedic: {b.category}"},
                "fullDescription": {"text": b.description[:500]},
            }
        )
    return rules, index_by_id


def build_sarif_from_code_response(resp: AnalyzeCodeResponse, *, artifact_uri: str = "snippet") -> dict:
    bugs = resp.bugs
    rules, idx = _rules_for_bugs(bugs)
    results = []
    for b in bugs:
        rid = b.rule_id or f"codemedic/{b.category}"
        results.append(_result(artifact_uri, b, idx[rid]))
    return _envelope(rules, results, driver_name="CodeMedic AI (single file)")


def build_sarif_from_github_response(resp: AnalyzeGitHubResponse) -> dict:
    all_rules: list[dict] = []
    rule_index: dict[str, int] = {}
    results: list[dict] = []

    def ensure_rule(b: BugReport) -> int:
        rid = b.rule_id or f"codemedic/{b.category}"
        if rid not in rule_index:
            rule_index[rid] = len(all_rules)
            all_rules.append(
                {
                    "id": rid,
                    "name": rid.split("/")[-1].replace("-", " "),
                    "shortDescription": {"text": f"CodeMedic: {b.category}"},
                    "fullDescription": {"text": b.description[:500]},
                }
            )
        return rule_index[rid]

    for f in resp.files:
        for b in f.bugs:
            ri = ensure_rule(b)
            results.append(_result(f.path, b, ri))

    return _envelope(all_rules, results, driver_name=f"CodeMedic AI — {resp.owner}/{resp.repo}")


def _envelope(rules: list[dict], results: list[dict], *, driver_name: str) -> dict:
    return {
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "CodeMedic AI",
                        "informationUri": "https://github.com/",
                        "rules": rules,
                        "fullName": driver_name,
                    }
                },
                "results": results,
            }
        ],
    }
