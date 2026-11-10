"""A9: passing IDs between requests (docs/plan/v4/37-postman-collections.md, section 11)."""

from __future__ import annotations

import re
from typing import Any

import jsonschema
import pytest

from apiripple.parse.models import CodeSample, Parameter
from apiripple.postman import VariableSpec
from apiripple.postman.chain import response_id_expression, singular
from tests.test_a9_postman import APS, SCHEMA, doc, env_of, requests_of, run


@pytest.mark.parametrize(
    ("data", "expression"),
    [
        ({"data": [{"id": "a"}]}, "json.data[0].id"),
        ({"results": [{"id": "a"}], "total": 1}, "json.results[0].id"),
        ({"data": {"id": "a"}}, "json.data.id"),
        ({"id": "a", "name": "x"}, "json.id"),
        ([{"id": "a"}], "json[0].id"),
        ({"data": []}, None),
        ({"data": [{"name": "x"}]}, None),
        ({"name": "x"}, None),
        ("text", None),
    ],
)
def test_the_place_of_an_id_in_a_response_comes_from_its_shape(
    data: Any, expression: str | None
) -> None:
    assert response_id_expression(data) == expression


def test_resource_words_are_made_singular() -> None:
    words = ("hubs", "projects", "Items", "categories", "address")
    assert [singular(w) for w in words] == ["hub", "project", "item", "category", "address"]


def listing(page_id: str, url: str, sample: str | None, **extra: Any) -> dict[str, Any]:
    samples = [CodeSample(content=sample)] if sample else []
    return doc(page_id, url=APS + url, samples=samples, **extra)


def chain_selection() -> list[dict[str, Any]]:
    return [
        listing("hubs", "/project/v1/hubs", '{"data": [{"id": "b.h1"}]}'),
        listing("projects", "/project/v1/hubs/{hubId}/projects", '{"data": [{"id": "b.p1"}]}'),
        listing("items", "/data/v1/projects/{projectId}/items", '{"results": [{"id": "i1"}]}'),
        listing(
            "item",
            "/data/v1/projects/{projectId}/items/{itemId}",
            None,
            uri=[Parameter(name="projectId", description="Remove the “b.” prefix.")],
        ),
        listing("make", "/x/things", '{"id": "t1"}', method="POST"),  # nothing uses a thingId
        listing("bare", "/y/widgets", None),  # no example, so no known shape
        listing("uses-widget", "/y/widgets/{widgetId}", None),
    ]


def by_name(result: Any) -> dict[str, dict[str, Any]]:
    return {r["name"]: r for r in requests_of(result.collection)}


def script_of(request: dict[str, Any]) -> str:
    return "\n".join(request["event"][0]["script"]["exec"])


def test_ids_are_passed_on_only_when_asked_and_only_where_the_data_shows_how() -> None:
    off = run(chain_selection())
    assert all("event" not in r for r in requests_of(off.collection))
    assert off.summary["chained"] == []

    result = run(chain_selection(), chain_ids=True)
    requests = by_name(result)
    chained = {c["request"]: c["variable"] for c in result.summary["chained"]}
    assert chained == {
        "GET hubs": "hubId",
        "GET projects": "projectId",  # the ID as entered, not the derived "without b" form
        "GET items": "itemId",
    }
    for name in ("GET item", "POST make", "GET bare", "GET uses-widget"):
        assert "event" not in requests[name], name
    projects = requests["GET projects"]
    assert projects["event"][0]["listen"] == "test"
    script = script_of(projects)
    assert "const id = json.data[0].id;" in script
    assert 'pm.environment.set("projectId", String(id))' in script
    assert "pm.response.code >= 200 && pm.response.code < 300" in script
    assert "const id = json.results[0].id;" in script_of(requests["GET items"])
    jsonschema.Draft4Validator(SCHEMA).validate(result.collection)


def test_a_chain_script_never_overwrites_a_value_the_user_entered() -> None:
    result = run(chain_selection(), chain_ids=True)
    scripts = [
        e["script"]["exec"] for r in requests_of(result.collection) for e in r.get("event", [])
    ]
    assert len(scripts) == 3
    for exec_lines in scripts:
        text = "\n".join(exec_lines)
        match = re.search(r'environment\.set\("([^"]+)"', text)
        assert match is not None
        assert f'!pm.environment.get("{match.group(1)}")' in text
        assert match.group(1) in env_of(result)


def test_chain_ids_follow_a_rename() -> None:
    result = run(
        chain_selection(),
        chain_ids=True,
        variables=[VariableSpec(name="hubId", rename_to="hub")],
    )
    assert "hub" in {c["variable"] for c in result.summary["chained"]}
    assert 'pm.environment.set("hub", String(id))' in script_of(by_name(result)["GET hubs"])
