# Customer Service Triage Agent

A deterministic customer-service triage workflow built with Python and LangGraph.
The first implementation milestone provides keyword-based routing, category-specific
responses, a shipping route, and urgent escalation.

## Setup

The project expects Python 3.12 or later and LangGraph. From the repository root:

```bash
python -m pip install langgraph
```

## Run

```bash
python demo.py
python -m unittest discover -s tests -v
```

The demo prints each message's LangGraph node path, category, action, and response.

## Architecture

```text
START -> input -> triage -> {billing | technical | general | complaint | shipping}
                           \-> escalate (if message contains "urgent")
category/escalate -> output -> END
```

The fixed-workflow comparison function is `baseline.classify`. The graph shares
the same deterministic keyword rules, then executes the selected response node.
When multiple categories have the same number of matched keywords, technical
troubleshooting wins ties; this handles the two ambiguous assignment examples
by addressing the operational blocker first. An unmatched message falls back to
the general response.

## Current limitations

This milestone does not yet query PeTTa/PLN, persist resolved cases, enrich cases
with mock tools, checkpoint or resume graph runs, or compare performance against
a labelled evaluation set. Keyword rules are intentionally transparent but can
miss unfamiliar wording. These are follow-on milestones in the supplied build
plan.
