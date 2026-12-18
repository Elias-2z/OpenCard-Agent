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


def test_general_creation_preserves_intent_and_delivery_ownership(system):
    client, gateway, lib, user, headers, auth = system
    description = "取件提醒：东门柜 00-1234，显示条目列表"
    route = "/v1/card-tasks"
    key = headers | {"Idempotency-Key": "generic-card"}
    response = client.post(route, headers=key, json={"description": description})
    assert response.status_code == 201
    request_id = response.json()["task"]["requestId"]
    task = lib.tasks.get(request_id)
    assert task.max_model_calls == 2
    assert client.post(route, headers=key, json={"description": description}).status_code == 200
    assert client.post(route, headers=key, json={"description": "changed"}).status_code == 409
    import json

    with lib.tasks._db() as db:
        original = json.loads(
            db.execute("SELECT body FROM tasks WHERE request_id=?", (request_id,)).fetchone()[0]
        )
    assert original["sizes"] == ["2x2", "2x4", "4x4"]
    assert original["description"] == description
    assert client.get(f"/v1/tasks/{request_id}/delivery", headers=headers).status_code == 409
    assert client.post(route, json={"description": description}).status_code == 401

    finished, _ = seed(system)
    delivery = client.get(f"/v1/tasks/{finished.request_id}/delivery", headers=headers)
    assert delivery.status_code == 200
    work_id = delivery.json()["workId"]
    assert lib.get(work_id).request_id == finished.request_id
    assert (
        client.get(f"/v1/tasks/{finished.request_id}/delivery", headers=headers).json()
        == delivery.json()
    )
    auth.register(Credentials(username="bobby", password="correct horse battery staple"), "local")
    token = auth.login(
        Credentials(username="bobby", password="correct horse battery staple"), "local"
    )
    foreign = {"Authorization": "Bearer " + token["accessToken"]}
    assert (
        client.get(f"/v1/tasks/{finished.request_id}/delivery", headers=foreign).status_code == 404
    )

    change = "把取件点改成北门，保留取件码 00-1234"
    revised = (
        client.post(
            f"/v1/works/{work_id}/versions",
            headers=headers | {"Idempotency-Key": "generic-edit"},
            json={"description": change},
        )
        .raise_for_status()
        .json()
    )
    with lib.tasks._db() as db:
        raw = json.loads(
            db.execute(
                "SELECT body FROM tasks WHERE request_id=?", (revised["requestId"],)
            ).fetchone()[0]
        )
    assert raw["description"] == change


def test_hap_download_is_verified_and_owned(system):
    import hashlib

    client, _, lib, _, headers, _ = system
    task, _ = seed(system)
    work = lib.index(task.request_id)
    route = f"/v1/works/{work.work_id}"
    detail = client.get(route, headers=headers).raise_for_status().json()
    response = client.get(route + "/hap", headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/octet-stream"
    assert hashlib.sha256(response.content).hexdigest() == detail["hapBundle"]["sha256"]
    assert len(response.content) == detail["hapBundle"]["bytes"]
    assert client.get(route + "/hap").status_code == 401
    assert client.get(route + "/hap?unexpected=1", headers=headers).status_code == 422
