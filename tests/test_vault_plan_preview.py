from __future__ import annotations

from apiripple.vault.plan_preview import print_publish_plan
from apiripple.vault.writer import VaultAction, VaultPlan, VaultPlanItem


def test_print_publish_plan_empty(capsys) -> None:
    print_publish_plan("acc_v1", VaultPlan())
    out = capsys.readouterr().out
    assert "acc_v1" in out
    assert "write" in out


def test_print_publish_plan_counts_and_lists_changes(capsys) -> None:
    plan = VaultPlan(
        items=[
            VaultPlanItem(VaultAction.WRITE, "APS/Acc/note.md", "acc_v1:note"),
            VaultPlanItem(VaultAction.SKIP, "APS/Acc/user.md", None, "user-owned"),
        ]
    )
    print_publish_plan("acc_v1", plan, limit=5)
    out = capsys.readouterr().out
    assert "APS/Acc/note.md" in out
    assert "APS/Acc/user.md" not in out
