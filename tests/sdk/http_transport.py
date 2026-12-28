import httpx
from fastapi.testclient import TestClient


def sdk_http_client(client: TestClient) -> httpx.Client:
    """Bridge Starlette's HTTPX2 test client to the SDK's classic HTTPX client."""

    def forward(request: httpx.Request) -> httpx.Response:
        # Do not borrow TestClient's private transport: HTTPX and HTTPX2 have
        # distinct request, response, and byte stream classes.
        with client.stream(
            request.method,
            str(request.url),
            headers=request.headers.raw,
            content=request.read(),
            follow_redirects=False,
        ) as response:
            return httpx.Response(
                status_code=response.status_code,
                headers=response.headers.raw,
                stream=httpx.ByteStream(b"".join(response.iter_raw())),
            )

    return httpx.Client(
        transport=httpx.MockTransport(forward),
        base_url=str(client.base_url),
        headers=client.headers.raw,
    )
