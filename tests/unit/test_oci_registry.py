"""Unit tests for OCI registry backend against an in-process fake registry."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest

pytest.importorskip("httpx")
pytest.importorskip("starlette")

import httpx  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import JSONResponse, Response  # noqa: E402
from starlette.routing import Route  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from devenv.core.errors import DevenvError  # noqa: E402
from devenv.registry import publish, pull  # noqa: E402


class _FakeOCI:
    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}
        self.manifests: dict[str, bytes] = {}
        self.uploads: dict[str, bytes] = {}
        self._n = 0

    def app(self) -> Starlette:
        async def start_upload(request: Request) -> Response:
            self._n += 1
            uid = f"upload-{self._n}"
            self.uploads[uid] = b""
            return Response(status_code=202, headers={"Location": f"/v2/_upload/{uid}"})

        async def put_upload(request: Request) -> Response:
            uid = request.path_params["uid"]
            digest = request.query_params.get("digest")
            data = await request.body()
            self.blobs[digest] = data
            self.uploads.pop(uid, None)
            return Response(status_code=201)

        async def put_manifest(request: Request) -> Response:
            name = request.path_params["name"]
            ref = request.path_params["ref"]
            body = await request.body()
            self.manifests[f"{name}:{ref}"] = body
            return Response(status_code=201)

        async def get_manifest(request: Request) -> Response:
            name = request.path_params["name"]
            ref = request.path_params["ref"]
            key = f"{name}:{ref}"
            if key not in self.manifests:
                return JSONResponse({"errors": [{"code": "MANIFEST_UNKNOWN"}]}, status_code=404)
            return Response(self.manifests[key], media_type="application/vnd.oci.image.manifest.v1+json")

        async def get_blob(request: Request) -> Response:
            digest = request.path_params["digest"]
            if digest not in self.blobs:
                return Response(status_code=404)
            return Response(self.blobs[digest], media_type="application/octet-stream")

        return Starlette(
            routes=[
                Route("/v2/{name:path}/blobs/uploads/", start_upload, methods=["POST"]),
                Route("/v2/_upload/{uid}", put_upload, methods=["PUT"]),
                Route("/v2/{name:path}/manifests/{ref}", put_manifest, methods=["PUT"]),
                Route("/v2/{name:path}/manifests/{ref}", get_manifest, methods=["GET"]),
                Route("/v2/{name:path}/blobs/{digest}", get_blob, methods=["GET"]),
            ]
        )


class _HttpxASGI:
    """Minimal httpx-like client over Starlette TestClient for injectable tests."""

    def __init__(self, app: Any) -> None:
        self._c = TestClient(app)

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        path = urlparse(url).path
        r = self._c.post(path, **kwargs)
        return httpx.Response(r.status_code, headers=r.headers, content=r.content)

    def put(self, url: str, **kwargs: Any) -> httpx.Response:
        parsed = urlparse(url)
        path = parsed.path
        if parsed.query:
            # TestClient accepts params separately; fold query into path for simplicity
            path = f"{path}?{parsed.query}"
        content = kwargs.get("content")
        headers = kwargs.get("headers")
        r = self._c.put(path, content=content, headers=headers)
        return httpx.Response(r.status_code, headers=r.headers, content=r.content)

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        path = urlparse(url).path
        headers = kwargs.get("headers")
        r = self._c.get(path, headers=headers)
        return httpx.Response(r.status_code, headers=r.headers, content=r.content)


def test_oci_publish_pull_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVENV_REGISTRY_TOKEN", "oci-test-token")
    fake = _FakeOCI()
    client = _HttpxASGI(fake.app())
    src = tmp_path / "payload.bin"
    src.write_bytes(b"oci-bytes-42")
    base = "http://registry.test"

    rec = publish(
        src=src,
        name="demo/app",
        version="1.0.0",
        backend="oci",
        base_url=base,
        http_client=client,
    )
    assert rec.digest.startswith("sha256:")
    assert hashlib.sha256(b"oci-bytes-42").hexdigest() in rec.digest

    dest = tmp_path / "out.bin"
    pulled = pull(
        name="demo/app",
        dest=dest,
        version="1.0.0",
        backend="oci",
        base_url=base,
        http_client=client,
    )
    assert dest.read_bytes() == b"oci-bytes-42"
    assert pulled.digest == rec.digest


def test_oci_requires_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEVENV_REGISTRY_TOKEN", raising=False)
    src = tmp_path / "f.bin"
    src.write_text("x")
    with pytest.raises(DevenvError) as ei:
        publish(
            src=src,
            name="pkg",
            version="1.0.0",
            backend="oci",
            base_url="http://registry.test",
            http_client=_HttpxASGI(_FakeOCI().app()),
        )
    assert ei.value.code == "authz"
