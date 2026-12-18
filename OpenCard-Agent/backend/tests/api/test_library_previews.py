"""Synthetic payloads and mocked attestations exercise selection, not real SDK rendering."""

import json
import struct
import zlib
from types import SimpleNamespace

import pytest
from test_library import ROOT, seed

from opencard.auth.types import Credentials
from opencard.contracts.adaptation import PreviewObservation
from opencard.contracts.internal import PortError
from opencard.library import previews
from opencard.library.types import LibraryError

pytest_plugins = ["test_library"]


def png():
    def chunk(kind, raw):
        return struct.pack(">I", len(raw)) + kind + raw + struct.pack(">I", zlib.crc32(kind + raw))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\xff\xff"))
        + chunk(b"IEND", b"")
    )


def capture(system, monkeypatch, *, provenance="sdk_previewer", execution="manual", wrong=False):
    view, _ = seed(system)
    library = system[2]
    work = library.index(view.request_id)
    pub, ctx = library.tasks.publications, library.context(work)
    shot = pub.publish(ctx, "screenshot", png())
    target = json.loads((ROOT / "backend/examples/display-targets-three-sizes.json").read_bytes())[
        "profiles"
    ][0]
    target["provenance"] = provenance
    observation = PreviewObservation.model_validate(
        {
            "case": {
                "caseId": "fixture-only",
                "target": target,
                "dataCaseId": "normal",
                "sourceSha256": "b" * 64,
                "inputSha256": "c" * 64,
            },
            "executionKind": execution,
            "renderer": "synthetic-test-only",
            "reviewer": "test",
            "recordedAt": "2026-12-10T00:00:00Z",
            "renderStatus": "PASS",
            "visualStatus": "FAIL",
            "note": "Fixture only, must not be cited as actual capture evidence",
            "screenshot": shot,
        }
    )
    observed = pub.publish(ctx, "raw_log", observation.model_dump_json(by_alias=True).encode())
    attachment_ref = pub.publish(ctx, "raw_log", b"mocked-attachment")
    # read_attachment already validates controlled preview variants. Isolate library selection.
    attachment = SimpleNamespace(
        production_source=work.refs["source_manifest"],
        production_card=work.refs["layout_spec"] if wrong else work.refs["card_spec"],
        observations=[observed],
    )
    monkeypatch.setattr(previews, "attachment_refs", lambda *args, **kwargs: [attachment_ref])
    monkeypatch.setattr(previews, "read_attachment", lambda *args, **kwargs: attachment)
    return library, work, shot


def test_bound_capture_keeps_failed_visual_status_and_verified_content(system, monkeypatch):
    library, work, shot = capture(system, monkeypatch)
    data = previews.preview(library, work, "2x2")
    assert data["kind"] == "SDK_CAPTURE"
    assert data["items"][0]["visualStatus"] == "FAIL"
    assert "ref" not in data["items"][0]
    # Controlled variants intentionally have a different source hash; attested mapping is used.
    key = data["items"][0]["previewId"]
    assert previews.image(library, work, key) == png()
    client, _, _, _, headers, _ = system
    result = client.get(f"/v1/works/{work.work_id}/previews/{key}/content", headers=headers)
    assert result.status_code == 200 and result.headers["content-type"] == "image/png"
    target = library.tasks.publications.files._request_root(library.context(work)) / shot.path
    target.write_bytes(b"broken")
    assert (
        client.get(f"/v1/works/{work.work_id}/previews/{key}/content", headers=headers).status_code
        == 409
    )


@pytest.mark.parametrize(
    "options", [{"wrong": True}, {"provenance": "synthetic"}, {"execution": "test"}]
)
def test_wrong_source_synthetic_and_test_captures_never_labelled_sdk(system, monkeypatch, options):
    library, work, _ = capture(system, monkeypatch, **options)
    assert previews.preview(library, work, "2x2")["kind"] != "SDK_CAPTURE"


def test_preview_size_limits_and_unknown_capture(system, monkeypatch):
    library, work, _ = capture(system, monkeypatch)
    key = previews.preview(library, work, "2x2")["items"][0]["previewId"]
    original = library.tasks.publications.files.read_verified

    def limited(context, ref, *, max_bytes=None):
        if ref.kind == "screenshot":
            raise PortError("ARTIFACT_TOO_LARGE", "fixture limit")
        return original(context, ref, max_bytes=max_bytes)

    monkeypatch.setattr(library.tasks.publications.files, "read_verified", limited)
    with pytest.raises(LibraryError) as error:
        previews.image(library, work, key)
    assert error.value.status == 413
    with pytest.raises(LibraryError) as error:
        previews.image(library, work, "pv_unknown")
    assert error.value.status == 404


def test_reading_card_uses_labelled_app_data_for_each_supported_size(system):
    client, _, library, _, headers, _ = system
    view, _ = seed(system, reading=True)
    work = library.index(view.request_id)
    for size in work.sizes:
        data = client.get(f"/v1/works/{work.work_id}/previews?size={size}", headers=headers).json()
        assert data["kind"] == "APP_RENDER"
        assert data["card"] == {"title": "离线书名", "completed": 80, "total": 200}
        assert "items" not in data


def test_trend_work_preview_preserves_gaps_units_details_and_ownership(system):
    payload = json.loads(
        (ROOT / "backend/tests/fixtures/final_acceptance/trend-c.json").read_bytes()
    )["fixedResponses"][0]["payload"]
    client, _, library, _, headers, auth = system
    credentials = Credentials(username="bobby", password="correct horse battery staple")
    auth.register(credentials, "other")
    other_headers = {"Authorization": "Bearer " + auth.login(credentials, "other")["accessToken"]}
    view, _ = seed(system, card_payload=payload)
    work = library.index(view.request_id)
    for size in work.sizes:
        response = client.get(f"/v1/works/{work.work_id}/previews?size={size}", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["kind"] == "APP_RENDER" and data["size"] == size
        assert "card" not in data and "items" not in data
        trend = data["trend"]
        assert trend["unit"] == "℃"
        assert [point["value"] for point in trend["points"]] == [19.5, 20, None, 20.5, 21]
        assert trend["points"][2]["label"] == "周三"
        assert any("21" in text for text in trend["details"])
    response = client.get(f"/v1/works/{work.work_id}/previews", headers=other_headers)
    assert response.status_code == 404
    assert client.get(f"/v1/works/{work.work_id}/previews").status_code == 401


def test_unsupported_trend_keeps_none_instead_of_fabricating_points(system):
    payload = json.loads(
        (ROOT / "backend/tests/fixtures/final_acceptance/trend-c.json").read_bytes()
    )["fixedResponses"][0]["payload"]
    payload["data"]["sample"]["temp_series"][3]["value"] = None
    payload["data"]["sample"]["temp_series"][4]["value"] = None
    view, _ = seed(system, card_payload=payload)
    library = system[2]
    work = library.index(view.request_id)
    assert previews.preview(library, work, "4x4")["kind"] == "NONE"
