"""Authenticated mobile routes using isolated users and synthetic delivery evidence."""

from test_library import seed

from opencard.auth.types import Credentials

pytest_plugins = ["test_library"]


def test_versions_branches_compare_and_replay(system):
    client, gateway, lib, _, headers, _ = system
    first, _ = seed(system, description="原版")
    work = lib.index(first.request_id)
    url = f"/v1/works/{work.work_id}"
    h = headers | {"Idempotency-Key": "second"}
    data = {"description": "  新版  "}
    second = client.post(url + "/versions", headers=h, json=data).raise_for_status().json()
    assert second["version"] == 2
    assert client.post(url + "/versions", headers=h, json=data).json() == second
    assert client.post(url + "/versions", headers=h, json={"description": "x"}).status_code == 409
    assert client.post(url + "/versions", headers=headers, json=data).status_code == 422
    seed(system, revision=second["requestId"], title="修改版")
    child = lib.index(second["requestId"])
    assert child.description == data["description"] and lib.get(work.work_id) == work
    assert lib.tasks.get(second["requestId"]).max_model_calls == 2
    diff = client.get(url + "/compare/" + child.work_id, headers=headers).raise_for_status().json()
    assert diff["before"] == "原版" and diff["after"] == data["description"]
    assert diff["layoutChanges"] == []
    other, _ = seed(system, key="unrelated")
    foreign = lib.index(other.request_id)
    assert client.get(url + "/compare/" + foreign.work_id, headers=headers).status_code == 404
    sibling = (
        client.post(url + "/versions", headers=h | {"Idempotency-Key": "branch"}, json=data)
        .raise_for_status()
        .json()
    )
    page = client.get(f"/v1/works/{child.work_id}/versions", headers=headers).json()
    assert page["current"] == child.request_id
    assert [x["requestId"] for x in page["items"]] == [
        sibling["requestId"],
        child.request_id,
        first.request_id,
    ]
    assert page["items"][0]["workId"] is None
    assert page["items"][1]["parent"] == first.request_id
    gateway.enabled = False
    assert (
        client.post(
            url + "/versions", headers=h | {"Idempotency-Key": "new"}, json=data
        ).status_code
        == 503
    )


def test_feedback_binding_and_access(system):
    client, _, lib, _, headers, auth = system
    view, _ = seed(system)
    work = lib.index(view.request_id)
    url = f"/v1/works/{work.work_id}"
    body = {"size": "2x4", "description": "书名显示不全", "category": "text_truncated"}
    credentials = Credentials(username="bobby", password="correct horse battery staple")
    auth.register(credentials, "other")
    other = {"Authorization": "Bearer " + auth.login(credentials, "other")["accessToken"]}
    for suffix in ["/versions", "/feedback", "/compare/" + work.work_id]:
        assert client.get(url + suffix).status_code == 401
        assert client.get(url + suffix, headers=other).status_code == 404
    assert client.post(url + "/feedback", headers=other, json=body).status_code == 404
    assert (
        client.post(
            url + "/versions",
            headers=other | {"Idempotency-Key": "other"},
            json={"description": "other"},
        ).status_code
        == 404
    )
    for extra in [{"size": "1x1"}, {"requestId": "other"}, {"description": "  "}]:
        assert client.post(url + "/feedback", headers=headers, json=body | extra).status_code == 422
    for _ in range(2):
        reply = client.post(url + "/feedback", headers=headers, json=body)
        assert reply.status_code == 201
        assert reply.json()["requestId"] == view.request_id
    records = client.get(url + "/feedback", headers=headers).json()
    assert records == {"items": [body], "total": 1}
    (feedback,) = lib.tasks.feedback(view.request_id)
    assert feedback.artifact_refs == [work.refs["layout_spec"]]
    assert lib.tasks.get(view.request_id).state == "COMPLETED"
