"""A9: Postman collection generation (docs/plan/v4/37-postman-collections.md): generator core."""

from __future__ import annotations

import copy
import json
import re
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import jsonschema
import pytest
from pydantic import ValidationError

from apiripple.parse.models import (
    CodeSample,
    HttpEndpoint,
    PageDocument,
    PageKind,
    Parameter,
    StatusCode,
)
from apiripple.parse.openapi import parse_spec
from apiripple.pipeline.normalize import normalized_document_hash
from apiripple.postman import (
    BuildError,
    CollectionSpec,
    ItemSpec,
    VariableSpec,
    build,
    package_zip,
    serialize,
)
from apiripple.postman.auth import normalize_context
from apiripple.postman.request import skeleton
from tests.test_a5_openapi import BASE, SPEC_URL, spec_bytes

SCHEMA = json.loads(
    (Path(__file__).parent / "fixtures" / "postman" / "collection-v2.1.0.json").read_text("utf-8")
)
APS = "https://developer.api.autodesk.com"


def doc(
    page_id: str,
    *,
    method: str = "GET",
    url: str = APS + "/data/v1/projects/{projectId}/items",
    auth: str = "user context required",
    scopes: tuple[str, ...] = ("data:read",),
    uri: list[Parameter] | None = None,
    body: list[Parameter] | None = None,
    headers: list[Parameter] | None = None,
    samples: list[CodeSample] | None = None,
    data_format: str = "JSON",
    status: list[StatusCode] | None = None,
    breadcrumb: list[str] | None = None,
    api_title: str = "Data Management API",
    name: str | None = None,
    **endpoint_extra: Any,
) -> dict[str, Any]:
    display = name or f"{method} {page_id}"
    return PageDocument(
        page_id=page_id,
        source_id="dm_v1",
        api_title=api_title,
        display_name=display,
        url_path=f"/{page_id}",
        cdn_source="cdn",
        portal_url=f"https://aps.autodesk.com/en/docs/{page_id}",
        breadcrumb=breadcrumb or ["API Reference", "HTTP Specification", "Items", display],
        kind=PageKind.HTTP_REFERENCE,
        endpoint=HttpEndpoint(
            method=method,
            title=display,
            description=f"Does {page_id}.",
            resource_url=url,
            auth_context=auth,
            data_format=data_format,
            scopes=list(scopes),
            uri_parameters=uri or [],
            body_parameters=body or [],
            headers=headers or [],
            code_samples=samples or [],
            status_codes=status or [],
            **endpoint_extra,
        ),
    ).model_dump(mode="json")


def run(docs: list[dict[str, Any]], **spec: Any) -> Any:
    store = {d["page_id"]: d for d in docs}
    items = [ItemSpec(page_id=d["page_id"]) for d in docs]
    return build(CollectionSpec(name=spec.pop("name", "My APIs"), items=items, **spec), store)


def requests_of(collection: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def walk(items: list[dict[str, Any]]) -> None:
        for node in items:
            if "item" in node:
                walk(node["item"])
            else:
                out.append(node)

    walk(collection["item"])
    return out


def env_of(result: Any) -> dict[str, dict[str, Any]]:
    return {v["key"]: v for v in result.environment["values"]}


# -- A9.0: enrichment fields never change a hash ----------------------------------------------

# Recorded on main before the enrichment fields existed.
PINNED = {
    "GET /items": (
        "sha256:d425ed508e03dc05fe152c51d378bb411f5eac5646ece1f4f28e977f5959f028",
        "073b368d45428dd8588e7a13428f7e08f299e1e82b6c56956993667bd5e74441",
    ),
    "GET /items/{id}": (
        "sha256:eca11aaa6f046c4ddbf5e359a95532af1336b740d2fc25ab293f099be53b84d8",
        "abdfe6bbc7b318bc7f0992d96ec2f2a5fc78e948bf210f61ba2030ecfedfcace",
    ),
    "POST /items": (
        "sha256:a36ed4e0d1116ad2912344e0056bafb89876b25f6fa12620f77ff57082e8f064",
        "814a674e4c08dfd08d37270ddc4b87b2364eb14fcb5934789930020141a21fcc",
    ),
}


def parsed(spec: dict[str, Any]) -> dict[str, PageDocument]:
    result = parse_spec(spec_bytes(spec), source_id="s", spec_url=SPEC_URL)
    return {d.display_name: d for d in result.documents}


def test_an_unchanged_spec_keeps_the_hashes_it_had_before_the_new_fields() -> None:
    for name, d in parsed(BASE).items():
        assert (d.content_hash, normalized_document_hash(d)) == PINNED[name]


def test_servers_and_examples_do_not_move_a_hash_but_are_kept() -> None:
    spec = copy.deepcopy(BASE)
    spec["servers"] = [{"url": "https://api.example.com/v1/"}, {"url": "/other"}]
    spec["paths"]["/items"]["post"]["requestBody"]["content"]["application/json"]["example"] = {
        "name": "pen"
    }
    docs = parsed(spec)
    for name, d in docs.items():
        assert (d.content_hash, normalized_document_hash(d)) == PINNED[name]
    post = docs["POST /items"].endpoint
    assert post is not None
    assert post.server_urls == ["https://api.example.com/v1", "https://api.example.com/other"]
    assert json.loads(post.request_example) == {"name": "pen"}


def test_parameter_location_is_filled_for_openapi_and_a_stored_page_without_it_still_loads() -> (
    None
):
    ep = parsed(BASE)["GET /items/{id}"].endpoint
    assert ep is not None and [(p.name, p.location) for p in ep.uri_parameters] == [("id", "path")]
    legacy = doc("old")
    for p in legacy["endpoint"]["uri_parameters"]:
        p.pop("location", None)
    legacy["endpoint"].pop("server_urls")
    legacy["endpoint"].pop("request_example")
    assert PageDocument.model_validate(legacy).endpoint.server_urls == []  # type: ignore[union-attr]


def test_operation_level_servers_win_over_path_and_document_servers() -> None:
    spec = copy.deepcopy(BASE)
    spec["servers"] = [{"url": "https://doc.example.com"}]
    spec["paths"]["/items"]["servers"] = [{"url": "https://path.example.com"}]
    spec["paths"]["/items"]["get"]["servers"] = [{"url": "https://op.example.com"}]
    docs = parsed(spec)
    assert docs["GET /items"].endpoint.server_urls == ["https://op.example.com"]  # type: ignore[union-attr]
    assert docs["POST /items"].endpoint.server_urls == ["https://path.example.com"]  # type: ignore[union-attr]
    assert docs["GET /items/{id}"].endpoint.server_urls == ["https://doc.example.com"]  # type: ignore[union-attr]


# -- URLs -------------------------------------------------------------------------------------


def test_path_templates_become_colon_variables_bound_to_environment_values() -> None:
    result = run(
        [
            doc(
                "a",
                uri=[Parameter(name="projectId", param_type="string", description="The project")],
            )
        ]
    )
    (req,) = requests_of(result.collection)
    url = req["request"]["url"]
    assert url["path"] == ["data", "v1", "projects", ":projectId", "items"]
    assert url["variable"] == [
        {"key": "projectId", "value": "{{projectId}}", "description": "The project"}
    ]
    assert url["raw"] == "{{base_url}}/data/v1/projects/:projectId/items"
    assert url["host"] == ["{{base_url}}"]
    assert env_of(result)["projectId"]["value"] == ""
    assert env_of(result)["base_url"]["value"] == APS


def test_raw_url_is_always_host_plus_path_with_no_missing_slash() -> None:
    result = run(
        [
            doc("a", url=APS + "/construction/sheets/v1/projects/{projectId}/sheets:batch-update"),
            doc("b", url=APS + "/authentication/v2/token", auth="no security required"),
        ]
    )
    for req in requests_of(result.collection):
        url = req["request"]["url"]
        assert url["raw"].split("?")[0] == "{{base_url}}/" + "/".join(url["path"])
        assert "}}construction" not in url["raw"] and "}}authentication" not in url["raw"]


def test_query_parameters_are_inferred_and_optional_ones_are_disabled() -> None:
    result = run(
        [
            doc(
                "a",
                uri=[
                    Parameter(name="projectId", required=True),
                    Parameter(name="limit", param_type="integer", description="(query) Page size"),
                    Parameter(name="filter[name]", required=True),
                ],
            )
        ]
    )
    url = requests_of(result.collection)[0]["request"]["url"]
    assert url["query"] == [
        {"key": "limit", "value": "", "description": "Page size", "disabled": True},
        {"key": "filter[name]", "value": ""},
    ]
    assert url["raw"].endswith("/items?filter[name]=")


def test_an_explicit_location_beats_the_inference() -> None:
    result = run(
        [
            doc(
                "a",
                url="/things/{id}",
                server_urls=["https://api.example.com/v2"],
                uri=[
                    Parameter(name="id", location="path"),
                    Parameter(name="id2", location="query"),
                ],
            )
        ]
    )
    url = requests_of(result.collection)[0]["request"]["url"]
    assert url["path"] == ["v2", "things", ":id"]
    assert [q["key"] for q in url["query"]] == ["id2"]


def test_the_commonest_server_is_base_url_and_others_get_their_own_variable() -> None:
    a = doc("a", url="https://one.example.com/x", auth="no security required")
    b = doc("b", url="https://one.example.com/y", auth="no security required")
    c = doc("c", url="https://two.example.com/z", auth="no security required")
    result = run([a, b, c])
    env = env_of(result)
    assert env["base_url"]["value"] == "https://one.example.com"
    assert env["base_url_two_example_com"]["value"] == "https://two.example.com"
    third = requests_of(result.collection)[2]["request"]["url"]
    assert third["raw"] == "{{base_url_two_example_com}}/z"


def test_a_bare_path_with_no_server_uses_base_url_and_warns() -> None:
    result = run([doc("a", url="/items", auth="no security required")])
    assert any("do not say which server" in w for w in result.warnings)
    assert env_of(result)["base_url"]["value"] == APS


def test_a_template_inside_a_segment_becomes_an_inline_variable() -> None:
    result = run([doc("a", url=APS + "/project/v1/hubs/b.{account_id}/projects")])
    req = requests_of(result.collection)[0]["request"]["url"]
    # The segment already spells "b.", so the request uses the ID without it.
    assert req["path"] == ["project", "v1", "hubs", "b.{{account_id_without_b}}", "projects"]
    assert {"account_id", "account_id_without_b"} <= set(env_of(result))


def test_path_names_that_differ_only_by_case_share_a_variable_and_warn() -> None:
    result = run(
        [
            doc("a", url=APS + "/x/{itemId}"),
            doc("b", url=APS + "/y/{itemid}"),
        ]
    )
    env = env_of(result)
    assert "itemId" in env and "itemid" not in env
    assert any("differ only by case" in w for w in result.warnings)
    second = requests_of(result.collection)[1]["request"]["url"]["variable"][0]
    assert second["value"] == "{{itemId}}"


# -- headers and bodies -----------------------------------------------------------------------


def test_authorization_is_dropped_content_type_is_derived_and_region_is_a_variable() -> None:
    result = run(
        [
            doc(
                "a",
                method="POST",
                body=[Parameter(name="name", param_type="string")],
                headers=[
                    Parameter(name="Authorization", required=True),
                    Parameter(name="Content-Type", required=True),
                    Parameter(name="x-ads-region", required=False, description="US or EMEA"),
                    Parameter(name="x-user-id", required=True, description="Act as a user"),
                ],
            )
        ]
    )
    headers = requests_of(result.collection)[0]["request"]["header"]
    by_key = {h["key"]: h for h in headers}
    assert "Authorization" not in by_key
    assert by_key["Content-Type"]["value"] == "application/json"
    assert by_key["x-ads-region"]["value"] == "{{region}}" and by_key["x-ads-region"]["disabled"]
    assert by_key["x-user-id"]["disabled"] is True
    assert env_of(result)["region"]["value"] == "US"


def test_a_get_with_no_body_has_no_body_and_no_content_type() -> None:
    result = run([doc("a", headers=[Parameter(name="Content-Type", required=True)])])
    request = requests_of(result.collection)[0]["request"]
    assert "body" not in request and request["header"] == []


def test_body_prefers_the_spec_example_then_curl_then_a_field_skeleton() -> None:
    curl = CodeSample(
        content=(
            "curl -X POST 'https://x' -H 'Authorization: Bearer SECRET123' "
            '-d \'{"from": "curl"}\''
        )
    )
    fields = [Parameter(name="name", param_type="string")]
    example = run(
        [doc("a", method="POST", request_example='{"from": "spec"}', body=fields, samples=[curl])]
    )
    from_curl = run([doc("b", method="POST", body=fields, samples=[curl])])
    from_fields = run([doc("c", method="POST", body=fields)])
    raws = [
        json.loads(requests_of(r.collection)[0]["request"]["body"]["raw"])
        for r in (example, from_curl, from_fields)
    ]
    assert raws == [{"from": "spec"}, {"from": "curl"}, {"name": ""}]
    for r in (example, from_curl, from_fields):
        assert "SECRET123" not in serialize(r.collection).decode()
        body = requests_of(r.collection)[0]["request"]["body"]
        assert body["options"] == {"raw": {"language": "json"}}


def test_a_curl_body_that_is_not_json_falls_back_to_fields_or_is_kept_with_a_warning() -> None:
    bad = CodeSample(content="curl -X POST 'https://x' -d '{ \"a\": ... }'")
    with_fields = run(
        [doc("a", method="POST", body=[Parameter(name="a", param_type="integer")], samples=[bad])]
    )
    assert json.loads(requests_of(with_fields.collection)[0]["request"]["body"]["raw"]) == {"a": 0}
    kept = run([doc("b", method="POST", samples=[bad])])
    assert requests_of(kept.collection)[0]["request"]["body"]["raw"] == '{ "a": ... }'
    assert any("not valid JSON" in w for w in kept.warnings)


def test_skeleton_nests_objects_and_arrays_of_objects_with_typed_placeholders() -> None:
    params = [
        Parameter(name="(body)", param_type="object", required=True),
        Parameter(name="name", param_type="string"),
        Parameter(name="count", param_type="integer"),
        Parameter(name="ok", param_type="boolean"),
        Parameter(name="tags", param_type="array<string>"),
        Parameter(name="owner", param_type="object", level=1),
        Parameter(name="id", param_type="string", level=2, parent_path="owner"),
        Parameter(name="lines", param_type="array<object>", level=1),
        Parameter(name="sku", param_type="string", level=2, parent_path="lines"),
    ]
    assert skeleton(params) == {
        "name": "",
        "count": 0,
        "ok": False,
        "tags": [],
        "owner": {"id": ""},
        "lines": [{"sku": ""}],
    }


def test_form_and_upload_bodies_use_the_matching_postman_mode() -> None:
    form = run(
        [
            doc(
                "a",
                method="POST",
                data_format="application/x-www-form-urlencoded",
                body=[Parameter(name="grant_type", required=True), Parameter(name="scope")],
                auth="no security required",
            ),
            doc(
                "b",
                method="PUT",
                data_format="application/octet-stream",
                auth="no security required",
            ),
        ]
    )
    first, second = (r["request"] for r in requests_of(form.collection))
    assert first["body"]["urlencoded"] == [
        {"key": "grant_type", "value": ""},
        {"key": "scope", "value": "", "disabled": True},
    ]
    assert first["header"][0]["value"] == "application/x-www-form-urlencoded"
    assert second["body"] == {"mode": "file", "file": {}}


def test_description_links_the_docs_and_a_json_sample_becomes_a_saved_example() -> None:
    result = run(
        [
            doc(
                "a",
                scopes=("data:read", "data:write"),
                samples=[
                    CodeSample(content="curl 'https://x'"),
                    CodeSample(content='{"ok": true}'),
                ],
                status=[StatusCode(code="200", description="OK"), StatusCode(code="404")],
            )
        ]
    )
    item = requests_of(result.collection)[0]
    assert "[Documentation](https://aps.autodesk.com/en/docs/a)" in item["request"]["description"]
    assert "`data:read`, `data:write`" in item["request"]["description"]
    (example,) = item["response"]
    assert example["code"] == 200 and json.loads(example["body"]) == {"ok": True}


# -- folders ----------------------------------------------------------------------------------


def test_folders_follow_the_strategy_and_names_stay_unique_within_a_folder() -> None:
    docs = [
        doc(
            "a",
            name="GET one",
            breadcrumb=["API Reference", "HTTP Specification", "Hubs", "Hubs", "GET one"],
        ),
        doc(
            "b",
            name="GET one",
            breadcrumb=["API Reference", "HTTP Specification", "Hubs", "Hubs", "GET one"],
        ),
        doc(
            "c",
            name="GET two",
            breadcrumb=["API Reference", "HTTP Specification", "Projects", "GET two"],
        ),
    ]

    def tree(collection: dict[str, Any]) -> list[Any]:
        return [
            (n["name"], tree({"item": n["item"]})) if "item" in n else n["name"]
            for n in collection["item"]
        ]

    nested = tree(run(docs).collection)
    assert nested == [
        ("Data Management API", [("Hubs", ["GET one", "GET one (2)"]), ("Projects", ["GET two"])])
    ]
    assert tree(run(docs, folder_strategy="by_api").collection) == [
        ("Data Management API", ["GET one", "GET one (2)", "GET two"])
    ]
    assert tree(run(docs, folder_strategy="flat").collection) == [
        "GET one",
        "GET one (2)",
        "GET two",
    ]


def test_a_folder_and_name_override_on_an_item_wins() -> None:
    store = {"a": doc("a")}
    spec = CollectionSpec(
        name="C", items=[ItemSpec(page_id="a", folder="Setup/First", name="Do the thing")]
    )
    result = build(spec, store)
    outer = result.collection["item"][0]
    assert outer["name"] == "Setup" and outer["item"][0]["name"] == "First"
    assert outer["item"][0]["item"][0]["name"] == "Do the thing"


# -- authentication ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("user context required", "user"),
        ("User context optional", "either"),
        ("App only", "app"),
        ("No security required", "none"),
        ("", "unknown"),
        ("oauth", "unknown"),
    ],
)
def test_auth_context_words_are_normalised(text: str, kind: str) -> None:
    assert normalize_context(text) == kind


def test_user_endpoints_get_the_oauth2_helper_with_the_union_of_scopes() -> None:
    result = run([doc("a", scopes=("data:read",)), doc("b", scopes=("data:write", "data:read"))])
    auth = result.collection["auth"]
    assert auth["type"] == "oauth2"
    fields = {f["key"]: f["value"] for f in auth["oauth2"]}
    assert fields["authUrl"] == "{{auth_base_url}}/authentication/v2/authorize"
    assert fields["accessTokenUrl"] == "{{auth_base_url}}/authentication/v2/token"
    assert fields["scope"] == "{{scopes_3lo}}" and fields["redirect_uri"] == "{{callback_url}}"
    env = env_of(result)
    assert env["scopes_3lo"]["value"] == "data:read data:write"
    assert env["callback_url"]["value"] == "https://oauth.pstmn.io/v1/callback"
    assert "event" not in result.collection and "access_token" not in env
    assert "auth" not in requests_of(result.collection)[0]["request"]


def test_app_endpoints_get_a_bearer_token_and_a_v2_token_script() -> None:
    result = run([doc("a", auth="app only", scopes=("bucket:read",))])
    assert result.collection["auth"]["bearer"][0]["value"] == "{{access_token}}"
    script = "\n".join(result.collection["event"][0]["script"]["exec"])
    assert "/authentication/v2/token" in script and "client_credentials" in script
    assert "v1/authenticate" not in script and "postman.set" not in script
    env = env_of(result)
    assert env["scopes_2lo"]["value"] == "bucket:read"
    assert env["access_token"]["type"] == "secret" and env["client_secret"]["type"] == "secret"


def test_a_mixed_selection_uses_both_and_leaves_no_security_requests_alone() -> None:
    result = run(
        [
            doc("user", auth="user context required", scopes=("data:read",)),
            doc("app", auth="app only", scopes=("bucket:read",)),
            doc("open", auth="no security required", scopes=()),
        ]
    )
    assert result.collection["auth"]["type"] == "bearer" and "event" in result.collection
    user, app, open_ = (r["request"] for r in requests_of(result.collection))
    assert (
        user["auth"]["type"] == "oauth2"
        and "auth" not in app
        and open_["auth"] == {"type": "noauth"}
    )
    assert any("both user (3-legged) and app (2-legged)" in w for w in result.warnings)
    env = env_of(result)
    assert env["scopes_3lo"]["value"] == "data:read" and env["scopes_2lo"]["value"] == "bucket:read"


def test_overrides_and_an_all_open_selection() -> None:
    user = doc("a", scopes=("data:read",))
    assert run([user], auth="2lo").collection["auth"]["type"] == "bearer"
    assert "event" in run([user], auth="2lo").collection
    bearer = run([user], auth="bearer_only")
    assert "event" not in bearer.collection and set(env_of(bearer)) == {
        "base_url",
        "access_token",
        "projectId",
    }
    open_ = run([doc("o", auth="no security required", scopes=())])
    assert open_.collection["auth"] == {"type": "noauth"} and "client_id" not in env_of(open_)


# -- variables --------------------------------------------------------------------------------


def test_secret_values_are_refused_and_never_exported() -> None:
    for name in ("client_secret", "access_token"):
        with pytest.raises(ValidationError):
            VariableSpec(name=name, value="hunter2")
    with pytest.raises(ValidationError):
        VariableSpec(name="mine", secret=True, value="hunter2")
    result = run(
        [doc("a")],
        variables=[
            VariableSpec(name="projectId", value="b.123"),
            VariableSpec(name="client_id", value="abc"),
        ],
    )
    env = env_of(result)
    assert env["projectId"]["value"] == "b.123" and env["client_id"]["value"] == "abc"
    assert env["client_secret"]["value"] == ""


def test_a_rename_is_applied_to_every_reference_and_a_custom_variable_is_added() -> None:
    result = run(
        [doc("a")],
        variables=[
            VariableSpec(name="client_id", rename_to="aps_client"),
            VariableSpec(name="projectId", rename_to="project"),
            VariableSpec(name="team", value="blue", description="Ours"),
        ],
    )
    text = serialize(result.collection).decode()
    assert "{{client_id}}" not in text and "{{aps_client}}" in text and "{{project}}" in text
    env = env_of(result)
    assert "client_id" not in env and "aps_client" in env and env["team"]["value"] == "blue"
    url = requests_of(result.collection)[0]["request"]["url"]
    assert url["variable"][0] == {"key": "projectId", "value": "{{project}}", "description": ""}
    assert next(v for v in result.summary["variables"] if v["name"] == "team")["custom"] is True


def test_a_rename_collision_or_a_bad_name_is_an_error() -> None:
    with pytest.raises(BuildError, match="would both be named"):
        run([doc("a")], variables=[VariableSpec(name="client_id", rename_to="client_secret")])
    with pytest.raises(ValidationError):
        VariableSpec(name="x", rename_to="has space")


def test_every_reference_is_defined_and_the_summary_counts_use() -> None:
    result = run(
        [
            doc("a"),
            doc("b", method="POST", url=APS + "/x/{projectId}"),
            doc("c", auth="app only", scopes=("s",)),
        ]
    )
    defined = set(env_of(result))
    text = serialize(result.collection).decode() + "\n".join(
        result.collection["event"][0]["script"]["exec"]
    )
    used = set(re.findall(r"\{\{([^{}]+)\}\}", text)) | set(
        re.findall(r'environment\.get\(\\?"([^"\\]+)', text)
    )
    assert used <= defined
    pid = next(v for v in result.summary["variables"] if v["name"] == "projectId")
    assert pid["used_by"] == 3  # all three use the default URL with {projectId}


def test_a_dangling_reference_is_a_build_error() -> None:
    from apiripple.postman.variables import undefined_references

    assert undefined_references({"a": ["{{known}}", "{{missing}}", "{{$guid}}"]}, {"known"}) == [
        "missing"
    ]
    assert undefined_references({"s": 'pm.environment.get("nope")'}, set()) == ["nope"]


# -- output -----------------------------------------------------------------------------------


def rich_selection() -> list[dict[str, Any]]:
    return [
        doc(
            "list",
            uri=[Parameter(name="projectId", required=True), Parameter(name="limit")],
            samples=[CodeSample(content='{"results": []}')],
            status=[StatusCode(code="200", description="OK")],
        ),
        doc(
            "create",
            method="POST",
            body=[
                Parameter(name="name", param_type="string"),
                Parameter(name="n", param_type="integer"),
            ],
            headers=[Parameter(name="x-ads-region")],
        ),
        doc(
            "upload",
            method="PUT",
            auth="app only",
            scopes=("data:create",),
            data_format="application/octet-stream",
        ),
        doc(
            "open",
            auth="no security required",
            scopes=(),
            url=APS + "/authentication/v2/token",
            method="POST",
            data_format="application/x-www-form-urlencoded",
            body=[Parameter(name="grant_type", required=True)],
        ),
    ]


def test_output_validates_against_the_postman_v2_1_schema() -> None:
    for kwargs in (
        {},
        {"auth": "2lo"},
        {"auth": "3lo"},
        {"auth": "bearer_only"},
        {"folder_strategy": "flat"},
    ):
        result = run(rich_selection(), **kwargs)
        jsonschema.Draft4Validator(SCHEMA).validate(result.collection)
        assert result.collection["info"]["schema"].endswith("/v2.1.0/collection.json")
        env = result.environment
        assert env["_postman_variable_scope"] == "environment"
        assert all(set(v) == {"key", "value", "type", "enabled"} for v in env["values"])


def test_two_builds_are_byte_identical_and_ids_survive_a_second_export() -> None:
    first, second = run(rich_selection()), run(rich_selection())
    assert serialize(first.collection) == serialize(second.collection)
    assert serialize(first.environment) == serialize(second.environment)
    name = "My APIs"
    assert package_zip(name, first.collection, first.environment) == package_zip(
        name, second.collection, second.environment
    )
    ids = [r["id"] for r in requests_of(first.collection)]
    assert len(set(ids)) == len(ids)
    reordered = run(list(reversed(rich_selection())))
    assert {r["id"] for r in requests_of(reordered.collection)} == set(ids)
    assert first.collection["info"]["_postman_id"] == reordered.collection["info"]["_postman_id"]


def test_the_zip_holds_both_files_named_from_the_collection() -> None:
    result = run(rich_selection(), name="ACC & Data: v2!")
    archive = zipfile.ZipFile(
        BytesIO(package_zip("ACC & Data: v2!", result.collection, result.environment))
    )
    assert archive.namelist() == [
        "acc-data-v2.postman_collection.json",
        "acc-data-v2.postman_environment.json",
    ]
    assert json.loads(archive.read(archive.namelist()[0]))["info"]["name"] == "ACC & Data: v2!"


def test_missing_and_non_endpoint_pages_are_reported_not_dropped_silently() -> None:
    guide = doc("guide")
    guide["kind"] = "guide"
    store = {"a": doc("a"), "guide": guide}
    spec = CollectionSpec(
        name="C", items=[ItemSpec(page_id="a"), ItemSpec(page_id="gone"), ItemSpec(page_id="guide")]
    )
    result = build(spec, store)
    assert result.missing == ["gone"] and result.summary["requests"] == 1
    assert any("no longer exist" in w for w in result.warnings)
    assert any("not an HTTP endpoint" in w for w in result.warnings)
    with pytest.raises(BuildError, match="at least one"):
        build(CollectionSpec(name="C", items=[ItemSpec(page_id="gone")]), store)


def test_a_spec_cannot_select_the_same_endpoint_twice() -> None:
    with pytest.raises(ValidationError):
        CollectionSpec(name="C", items=[ItemSpec(page_id="a"), ItemSpec(page_id="a")])


def test_openapi_operations_build_with_their_own_server_and_example() -> None:
    spec = copy.deepcopy(BASE)
    spec["servers"] = [{"url": "https://api.example.com/v1"}]
    spec["paths"]["/items"]["post"]["requestBody"]["content"]["application/json"]["example"] = {
        "name": "pen"
    }
    docs = parsed(spec)
    store = {
        n: {**d.model_dump(mode="json"), "page_id": f"p{i}"}
        for i, (n, d) in enumerate(docs.items())
    }
    by_id = {d["page_id"]: d for d in store.values()}
    spec_ = CollectionSpec(name="Items", items=[ItemSpec(page_id=p) for p in by_id])
    result = build(spec_, by_id)
    jsonschema.Draft4Validator(SCHEMA).validate(result.collection)
    by_name = {r["name"]: r["request"] for r in requests_of(result.collection)}
    assert by_name["POST /items"]["url"]["raw"] == "{{base_url}}/v1/items"
    assert json.loads(by_name["POST /items"]["body"]["raw"]) == {"name": "pen"}
    assert env_of(result)["base_url"]["value"] == "https://api.example.com"
    get_one = by_name["GET /items/{id}"]["url"]
    assert get_one["path"] == ["v1", "items", ":id"] and get_one["variable"][0]["value"] == "{{id}}"


# -- golden files -----------------------------------------------------------------------------

GOLDEN = Path(__file__).parent / "golden" / "postman"


def _golden_cases() -> dict[str, Any]:
    spec = copy.deepcopy(BASE)
    spec["servers"] = [{"url": "https://api.example.com/v1"}]
    spec["paths"]["/items"]["post"]["requestBody"]["content"]["application/json"]["example"] = {
        "name": "pen"
    }
    openapi = {
        f"p{i}": {**d.model_dump(mode="json"), "page_id": f"p{i}"}
        for i, d in enumerate(parsed(spec).values())
    }
    selection = rich_selection()
    user_only = [d for d in selection if d["page_id"] in ("list", "create")]
    app_only = [d for d in selection if d["page_id"] in ("upload", "open")]
    cases: dict[str, Any] = {}
    for name, docs in (("user", user_only), ("app", app_only), ("mixed", selection)):
        store = {d["page_id"]: d for d in docs}
        cases[name] = build(
            CollectionSpec(name=f"Golden {name}", items=[ItemSpec(page_id=p) for p in store]), store
        )
    cases["openapi"] = build(
        CollectionSpec(name="Golden openapi", items=[ItemSpec(page_id=p) for p in openapi]), openapi
    )
    return cases


@pytest.mark.parametrize("case", ["user", "app", "mixed", "openapi"])
def test_golden_collections_and_environments(case: str, request: pytest.FixtureRequest) -> None:
    result = _golden_cases()[case]
    produced = {
        f"{case}.postman_collection.json": serialize(result.collection),
        f"{case}.postman_environment.json": serialize(result.environment),
    }
    for filename, content in produced.items():
        path = GOLDEN / filename
        if request.config.getoption("--update-golden"):
            GOLDEN.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        else:
            assert path.is_file(), f"Missing golden file {filename}; run with --update-golden"
            assert content == path.read_bytes(), (
                f"{filename} changed; review it, then --update-golden"
            )


# -- the "b." prefix on account, hub and project IDs --------------------------------------------

from apiripple.postman.ids import id_form  # noqa: E402

B_WORDINGS = [
    ("The Forma project ID. Must be a UUID or a project ID of the form “b.{UUID}”.", "either"),
    ("You can use a project ID either with a “b.” prefix or without a “b.” prefix.", "either"),
    ('you need to remove the " b. " prefix. For example', "without"),
    ("call GET hubs in the Data Management API and remove the “b.” prefix.", "without"),
    ('the hub ID used in the Data Management API, with the " b. " prefix removed.', "without"),
    ("Project IDs to Data Management Project IDs, prefix them withb.For example", "with"),
    ("Prefix the ID with b. for Data Management.", "with"),
    ("The ID of the hub.", ""),
    ("", ""),
]


@pytest.mark.parametrize(("text", "form"), B_WORDINGS)
def test_the_b_prefix_form_is_read_from_the_parameter_description(text: str, form: str) -> None:
    assert id_form(text) == form


def ids_selection() -> list[dict[str, Any]]:
    return [
        doc(
            "dm",
            url=APS + "/project/v1/hubs/{hub_id}/projects/{project_id}",
            uri=[
                Parameter(name="hub_id", description="Prefix the ID with b. for Data Management."),
                Parameter(
                    name="project_id", description="Prefix the ID with b. for Data Management."
                ),
            ],
        ),
        doc(
            "issues",
            url=APS + "/construction/issues/v1/projects/{projectId}/issues",
            uri=[Parameter(name="projectId", description="Remove the “b.” prefix.")],
        ),
        doc(
            "either",
            url=APS + "/construction/forms/v1/projects/{projectId}/forms",
            uri=[Parameter(name="projectId", description="A UUID or the form “b.{UUID}”.")],
        ),
    ]


def test_one_id_variable_serves_every_form_and_a_script_derives_the_rest() -> None:
    result = run(ids_selection())
    urls = [r["request"]["url"] for r in requests_of(result.collection)]
    values = [{v["key"]: v["value"] for v in u["variable"]} for u in urls]
    assert values[0] == {"hub_id": "{{hub_id_with_b}}", "project_id": "{{project_id_with_b}}"}
    assert values[1] == {"projectId": "{{project_id_without_b}}"}
    assert values[2] == {"projectId": "{{project_id}}"}  # either form: as the user entered it
    env = env_of(result)
    assert {"project_id", "project_id_with_b", "project_id_without_b", "hub_id"} <= set(env)
    assert "projectId" not in env and "hub_id_without_b" not in env
    script = "\n".join(result.collection["event"][0]["script"]["exec"])
    assert 'pm.environment.get("project_id")' in script
    assert 'set("project_id_with_b"' in script and 'set("project_id_without_b"' in script
    assert 'set("hub_id_with_b"' in script and 'set("hub_id_without_b"' not in script
    notes = result.collection["info"]["description"]
    assert "with or without the `b.` prefix" in notes
    assert "`project_id`" in notes and "project_id_with_b" not in notes
    jsonschema.Draft4Validator(SCHEMA).validate(result.collection)


def test_the_derived_forms_follow_a_rename_and_the_id_script_comes_before_the_token_script() -> (
    None
):
    docs = [
        *ids_selection(),
        doc("app", auth="app only", scopes=("s",), url=APS + "/x/{projectId}"),
    ]
    result = run(docs, variables=[VariableSpec(name="project_id", rename_to="proj")])
    env = env_of(result)
    assert {"proj", "proj_with_b", "proj_without_b"} <= set(env) and "project_id" not in env
    text = serialize(result.collection).decode()
    assert "{{proj_with_b}}" in text and "{{project_id" not in text
    lines = result.collection["event"][0]["script"]["exec"]
    joined = "\n".join(lines)
    assert joined.index('get("proj")') < joined.index("/authentication/v2/token")


def test_a_collection_with_no_prefix_sensitive_ids_has_no_id_script() -> None:
    plain = run([doc("a", url=APS + "/things/{thingId}")])
    assert "event" not in plain.collection
    mentioned = run([doc("b", url=APS + "/x/{projectId}", uri=[Parameter(name="projectId")])])
    assert "event" not in mentioned.collection  # nothing says which form, so no derived variables
