import gzip

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.testclient import TestClient

from sdks.python.src.honcho.client import Honcho
from tests.sdk.http_transport import sdk_http_client


def test_sdk_testclient_transport():
    """Exercise the classic HTTPX client against Starlette's test client."""
    app = FastAPI()

    async def echo(request: Request) -> Response:
        body = await request.body()
        response = Response(
            content=gzip.compress(body),
            headers={
                "Content-Encoding": "gzip",
                "X-Query": request.query_params["value"],
                "X-Request": request.headers["X-Request"],
            },
        )
        response.headers.append("Set-Cookie", "a=1")
        response.headers.append("Set-Cookie", "b=2")
        return response

    async def redirect() -> RedirectResponse:
        return RedirectResponse("/echo")

    app.add_api_route("/echo", echo, methods=["POST"])
    app.add_api_route("/redirect", redirect, methods=["GET"])

    with TestClient(app) as client, sdk_http_client(client) as http_client:
        with http_client.stream(
            "POST", "/echo?value=42", content=b"hello", headers={"X-Request": "yes"}
        ) as response:
            assert response.status_code == 200
            assert response.read() == b"hello"
            assert response.headers["X-Query"] == "42"
            assert response.headers["X-Request"] == "yes"
            assert response.headers.get_list("Set-Cookie") == ["a=1", "b=2"]

        response = http_client.get("/redirect", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["Location"] == "/echo"


def test_sdk_peer_creation_via_testclient():
    """Exercise SDK workspace initialization and peer creation without a database."""
    app = FastAPI()
    requests: list[str] = []

    async def create_workspace(request: Request) -> JSONResponse:
        assert await request.json() == {"id": "test-workspace"}
        requests.append("workspace")
        return JSONResponse({"id": "test-workspace"}, status_code=201)

    async def create_peer(request: Request) -> JSONResponse:
        assert await request.json() == {"id": "test-peer"}
        requests.append("peer")
        return JSONResponse(
            {
                "id": "test-peer",
                "workspace_id": "test-workspace",
                "created_at": "2026-12-28T00:00:00Z",
                "metadata": {"verified": True},
            },
            status_code=201,
        )

    app.add_api_route("/v3/workspaces", create_workspace, methods=["POST"])
    app.add_api_route(
        "/v3/workspaces/test-workspace/peers", create_peer, methods=["POST"]
    )

    with TestClient(app) as client, sdk_http_client(client) as http_client:
        sdk = Honcho(
            workspace_id="test-workspace",
            base_url=str(client.base_url),
            api_key="test-only",
            http_client=http_client,
            max_retries=0,
        )
        peer = sdk.peer("test-peer")
        assert peer.id == "test-peer"
        assert peer.metadata == {"verified": True}

    assert requests == ["workspace", "peer"]
