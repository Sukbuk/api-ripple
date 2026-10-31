"""Format a notification payload as a Teams incoming-webhook card (33 section 8).

The payload carries change ids, risk, basis and evidence links, never note content.
"""

from __future__ import annotations

from typing import Any

from apiripple.intel.risk import RISK_LABELS


def teams_card(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    label = RISK_LABELS.get(str(payload.get("technical_risk") or "unknown"), "Unclassified")
    facts = [
        {"title": "Risk", "value": label},
        {"title": "Basis", "value": str(payload.get("risk_basis") or "no rule")},
        {"title": "Change", "value": str(payload.get("change_id") or "")},
    ]
    body: list[dict[str, Any]] = [
        {
            "type": "TextBlock",
            "weight": "Bolder",
            "size": "Medium",
            "wrap": True,
            "text": f"{label}: {payload.get('message') or event_type}",
        },
        {"type": "FactSet", "facts": [f for f in facts if f["value"]]},
    ]
    actions = []
    if payload.get("evidence_url"):
        actions.append(
            {
                "type": "Action.OpenUrl",
                "title": "Open evidence",
                "url": str(payload["evidence_url"]),
            }
        )
    return {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": body,
                    "actions": actions,
                },
            }
        ],
    }
