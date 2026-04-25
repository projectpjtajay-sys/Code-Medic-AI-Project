"""
Generate review-style Word document for CodeMedic AI (project root).
Requires: pip install python-docx
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    out = root / "copy-paper (2).docx"

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)

    title = doc.add_heading(
        "CodeMedic AI: A Web-Coupled Pipeline for Rule-Based and "
        "LLM-Assisted Code Review, Repair, and Explanation",
        0,
    )
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("[Author Names, Department, University, Country]")
    r.italic = True

    doc.add_heading("Abstract", level=1)
    doc.add_paragraph(
        "Software defects and unsafe idioms remain costly to find and explain, especially in "
        "teaching and small-team settings where large commercial static-analysis suites can be "
        "heavy or costly. This work presents CodeMedic AI, a demonstrator system that unifies "
        "lightweight static checks, optional local large-language-model (LLM) assistance, and a "
        "browser dashboard behind a single HTTP API. The server discovers or accepts a language "
        "hint, extracts coarse structure, runs deterministic detectors with stable rule identifiers, "
        "optionally augments findings with an LLM, proposes fixes through a mix of safe rewrite "
        "rules and model-generated patches, and narrates changes in plain language. The same core "
        "pipeline supports pasted snippets, multi-file GitHub analysis with filters and optional "
        "background jobs, diff-scoped (pull-request-style) reporting, SARIF export, and "
        "SQLite-backed run history with search and paging. Configuration limits LLM use for "
        "latency and payload size. The implementation couples FastAPI (Python) with Angular "
        "(TypeScript) and an optional Ollama runtime. The contribution is an integrated, "
        "reproducible workflow for analyze–detect–fix–explain, aimed at education and rapid "
        "audit rather than replacing full industrial analyzers."
    )

    doc.add_heading("Index Terms", level=1)
    doc.add_paragraph(
        "Automated program repair, static analysis, large language models, software engineering "
        "tools, SARIF, web applications, FastAPI, Angular."
    )

    doc.add_heading("I. INTRODUCTION", level=1)
    doc.add_paragraph(
        "Manual code review scales poorly. Automated methods span static analysis, automated "
        "program repair (APR), and, more recently, generative models trained on source code. "
        "Industrial teams often chain many tools; students and small projects still need a single "
        "place to paste code, see issues, obtain a suggested fix, and read why a change matters—"
        "without mandatory cloud API keys."
    )
    doc.add_paragraph(
        "CodeMedic AI addresses that gap with a sequential multi-stage pipeline exposed as REST "
        "endpoints and consumed by a single-page application. The design combines transparent "
        "rules for trust and speed with optional LLM steps for breadth. If the LLM host is absent "
        "or times out, rule-based results still return. The system aligns with interchange standards "
        "(SARIF) and operational needs (history, async jobs, diff-limited reporting)."
    )
    doc.add_paragraph(
        "Scope. The tool targets demonstration, coursework, and lightweight review, not "
        "certification of safety-critical systems. Section II reviews related work. Section III "
        "states objectives. Section IV describes architecture and workflow. Section V summarizes "
        "capabilities. Section VI concludes."
    )

    doc.add_heading("II. LITERATURE REVIEW", level=1)
    doc.add_paragraph(
        "Automated program repair and bug fixing. Classical APR searches patch spaces using tests "
        "or heuristics; surveys organize strategies, oracles, and evaluation [1], [2]. Search-based "
        "repair such as GenProg [3] shaped generate-and-validate thinking. CodeMedic does not "
        "implement full search-based APR; it uses deterministic rewrites and LLM proposals while "
        "sharing the motivation of shortening the path from fault to patch."
    )
    doc.add_paragraph(
        "Machine learning and big code. Surveys describe representation, tasks, and risks when "
        "learning from corpora [4]. Work on evaluating LLMs on code [5] motivates using models for "
        "generation while warning of incorrect or insecure outputs. CodeMedic reflects that by "
        "bounding LLM calls with timeouts, optional skipping when rules already fire, and caps on "
        "input size."
    )
    doc.add_paragraph(
        "Static analysis and interchange. Practice relies on weakness taxonomies such as CWE [6] "
        "and machine-readable reporting. SARIF [7] standardizes locations, rules, and messages for "
        "tool chains. CodeMedic exposes stable rule identifiers and SARIF export for interoperability "
        "at prototype scale."
    )
    doc.add_paragraph(
        "Pull-based review. Empirical work stresses changed lines as the unit of attention [8]. "
        "CodeMedic’s diff-scoped mode filters findings to lines touched between two versions, "
        "reducing noise when most of a file is stable."
    )
    doc.add_paragraph(
        "Gap. Much research treats repair, analysis, or LLM evaluation separately. CodeMedic "
        "integrates detection, optional LLM augmentation, fix suggestion, explanation, repository "
        "ingestion, job polling, and history in one deployable stack suited to teaching."
    )

    doc.add_heading("III. PROBLEM STATEMENT AND OBJECTIVES", level=1)
    doc.add_paragraph(
        "Problem. Learners and developers need a low-friction way to find likely defects and "
        "smells, obtain a concrete revised program or partial fix, read a short justification, and "
        "optionally scope analysis to a change or a subset of repository files—without stitching "
        "disconnected tools."
    )
    doc.add_paragraph(
        "Objectives. (O1) A consistent JSON contract between analyzer and UI. (O2) Multi-language "
        "support via hints and rule packs, with AST where applicable. (O3) Graceful degradation "
        "without a local LLM. (O4) Traceability via rule ids, SARIF, and persisted runs. (O5) "
        "Responsive operation via workers, LLM suppression, and line caps."
    )

    doc.add_heading("IV. PROPOSED SYSTEM: ARCHITECTURE AND WORKFLOW", level=1)
    doc.add_heading("A. High-level architecture", level=2)
    doc.add_paragraph(
        "Backend (BE/): FastAPI; routers for analyze, history, system, settings, jobs, export. "
        "Frontend (FE/): Angular SPA; dashboard, history, settings, system status; dev proxy to "
        "the API. Optional LLM: Ollama-compatible generate endpoint; health via model tags."
    )
    doc.add_heading("B. Core pipeline (snippet analysis)", level=2)
    doc.add_paragraph(
        "(1) Code analyzer: language resolution; Python AST and symbol lists; heuristic structure "
        "for other languages. (2) Bug detector: BugReport items with rule_id; optional LLM "
        "supplement. (3) Post-processing: severity floor, ignore directives, deduplication. "
        "(4) Fix generator: LLM or deterministic transforms (e.g., guarded except handling, safe "
        "JavaScript rewrites). (5) Explanation agent: LLM or template from findings and before/"
        "after text."
    )
    doc.add_heading("C. Repository and operations", level=2)
    doc.add_paragraph(
        "GitHub: tree walk, extension filter, branch, path prefix, fnmatch globs, file cap, "
        "parallel per-file analysis. Async jobs with polling. Diff analysis: detect on head, "
        "restrict to changed line regions versus base. History: SQLite with query, kind filter, "
        "pagination. Export: SARIF JSON."
    )
    doc.add_heading("D. Frontend workflow", level=2)
    doc.add_paragraph(
        "Users choose language and severity, paste code or configure repository analysis, run "
        "sync or async jobs, inspect issues and side-by-side fixes, read explanations, download "
        "SARIF, and browse history."
    )

    doc.add_heading("V. SUMMARY OF IMPLEMENTED FEATURES", level=1)
    doc.add_paragraph(
        "Multi-language hints and detectors; stable rule_id; SARIF export; ignore directives; "
        "GitHub filters; async jobs; SQLite history; diff-scoped analysis; configurable LLM and "
        "parallel workers."
    )

    doc.add_heading("VI. CONCLUSION", level=1)
    doc.add_paragraph(
        "CodeMedic AI delivers a teaching-oriented stack that unifies detection, optional "
        "generative repair, explanation, repository ingestion, standardized export, and history. "
        "Future work may add stronger parsers, formal oracles, classroom user studies, and deeper "
        "security rule packs while retaining modular agent boundaries."
    )

    doc.add_heading("REFERENCES", level=1)
    refs = [
        "[1] L. Gazzola, D. Micucci, and L. Mariani, “Automatic software repair: A survey on "
        "techniques and tools,” ACM Computing Surveys, vol. 51, no. 1, 2019.",
        "[2] M. Monperrus, “Automatic software repair: A bibliography,” ACM Computing Surveys, "
        "vol. 51, no. 1, 2018.",
        "[3] C. Le Goues et al., “A systematic study of automated program repair: Fixing 55 out of "
        "105 bugs for $8 each,” in Proc. ICSE, 2012.",
        "[4] M. Allamanis et al., “A survey of machine learning for big code and naturalness,” "
        "ACM Computing Surveys, vol. 51, no. 4, 2018.",
        "[5] M. Chen et al., “Evaluating large language models trained on code,” arXiv:2107.03374, "
        "2021.",
        "[6] MITRE, CWE—Common Weakness Enumeration. https://cwe.mitre.org/",
        "[7] OASIS, Static Analysis Results Interchange Format (SARIF) Version 2.1.0, OASIS "
        "Standard, 2019.",
        "[8] G. Gousios, M. Pinzger, and A. van Deursen, “An exploratory study of the pull-based "
        "software development model,” in Proc. ICSE, 2014.",
    ]
    for r in refs:
        doc.add_paragraph(r, style="List Paragraph")

    doc.save(out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
