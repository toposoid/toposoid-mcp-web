'''
  Copyright (C) 2025  Linked Ideal LLC.[https://linked-ideal.com/]
 
  This program is free software: you can redistribute it and/or modify
  it under the terms of the GNU Affero General Public License as
  published by the Free Software Foundation, version 3.
 
  This program is distributed in the hope that it will be useful,
  but WITHOUT ANY WARRANTY; without even the implied warranty of
  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
  GNU Affero General Public License for more details.
 
  You should have received a copy of the GNU Affero General Public License
  along with this program.  If not, see <http://www.gnu.org/licenses/>.
'''

"""ApiTokenMiddleware の単体テスト。
"""

from unittest.mock import Mock

import httpx
import pytest

# TODO: 実際の配置場所に合わせて変更する
import middleware as middleware_module
from middleware import ApiTokenMiddleware

VALID_HEADER = {
    "X_TOPOSOID_TRANSVERSAL_STATE": (
        '{"userId":"ossuser","username":"guest",'
        '"roleId":0,"csrfToken":"hogehoge"}'
    )
}


class DownstreamApp:
    """認証成功後に呼ばれる、テスト用のASGIアプリ。"""

    def __init__(self) -> None:
        self.called = False
        self.transversal_state = None

    async def __call__(self, scope, receive, send) -> None:
        self.called = True
        self.transversal_state = scope.get("state", {}).get(
            "transversal_state"
        )

        body = b'{"status":"OK"}'
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


@pytest.fixture
def token_store(monkeypatch) -> Mock:
    """ミドルウェアが使用するトークンストアをモックに差し替える。"""

    store = Mock()
    monkeypatch.setattr(
        middleware_module,
        "IN_MEMORY_DB_UTILS",
        store,
    )
    return store


async def request(app, headers=None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        return await client.post("/mcp", headers=headers)


@pytest.mark.asyncio
async def test_valid_token_allows_request(token_store: Mock) -> None:
    token_store.checkAPIToken.return_value = True
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(app, VALID_HEADER)

    assert response.status_code == 200
    assert response.json() == {"status": "OK"}
    assert downstream.called is True
    assert downstream.transversal_state.userId == "ossuser"
    token_store.checkAPIToken.assert_called_once()


@pytest.mark.asyncio
async def test_missing_header_returns_401(token_store: Mock) -> None:
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(app)

    assert response.status_code == 401
    assert response.json() == {
        "status": "ERROR",
        "message": "TransversalState header is required",
    }
    assert downstream.called is False
    token_store.checkAPIToken.assert_not_called()


@pytest.mark.asyncio
async def test_invalid_header_json_returns_401(token_store: Mock) -> None:
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(
        app,
        {"X-TOPOSOID-TRANSVERSAL-STATE": "not-json"},
    )

    assert response.status_code == 401
    assert response.json() == {
        "status": "ERROR",
        "message": "Invalid TransversalState format",
    }
    assert downstream.called is False
    token_store.checkAPIToken.assert_not_called()


@pytest.mark.asyncio
async def test_invalid_token_returns_401(token_store: Mock) -> None:
    token_store.checkAPIToken.return_value = False
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(app, VALID_HEADER)

    assert response.status_code == 401
    assert response.json() == {
        "status": "ERROR",
        "message": "Invalid API token",
    }
    assert downstream.called is False
    token_store.checkAPIToken.assert_called_once()


@pytest.fixture
def token_store(monkeypatch) -> Mock:
    """ミドルウェアが使用するトークンストアをモックに差し替える。"""

    store = Mock()
    monkeypatch.setattr(
        middleware_module,
        "IN_MEMORY_DB_UTILS",
        store,
    )
    return store


async def request(app, headers=None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        return await client.post("/mcp", headers=headers)


@pytest.mark.asyncio
async def test_valid_token_allows_request(token_store: Mock) -> None:
    token_store.checkAPIToken.return_value = True
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(app, VALID_HEADER)

    assert response.status_code == 200
    assert response.json() == {"status": "OK"}
    assert downstream.called is True
    assert downstream.transversal_state.userId == "ossuser"
    token_store.checkAPIToken.assert_called_once()


@pytest.mark.asyncio
async def test_missing_header_returns_401(token_store: Mock) -> None:
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(app)

    assert response.status_code == 401
    assert response.json() == {
        "status": "ERROR",
        "message": "TransversalState header is required",
    }
    assert downstream.called is False
    token_store.checkAPIToken.assert_not_called()


@pytest.mark.asyncio
async def test_invalid_header_json_returns_401(token_store: Mock) -> None:
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(
        app,
        {"X-TOPOSOID-TRANSVERSAL-STATE": "not-json"},
    )

    assert response.status_code == 401
    assert response.json() == {
        "status": "ERROR",
        "message": "Invalid TransversalState format",
    }
    assert downstream.called is False
    token_store.checkAPIToken.assert_not_called()


@pytest.mark.asyncio
async def test_invalid_token_returns_401(token_store: Mock) -> None:
    token_store.checkAPIToken.return_value = False
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(app, VALID_HEADER)

    assert response.status_code == 401
    assert response.json() == {
        "status": "ERROR",
        "message": "Invalid API token",
    }
    assert downstream.called is False
    token_store.checkAPIToken.assert_called_once()


@pytest.mark.asyncio
async def test_token_store_failure_returns_503(token_store: Mock) -> None:
    token_store.checkAPIToken.side_effect = RuntimeError(
        "cache server unavailable"
    )
    downstream = DownstreamApp()
    app = ApiTokenMiddleware(downstream)

    response = await request(app, VALID_HEADER)

    assert response.status_code == 503
    assert response.json() == {
        "status": "ERROR",
        "message": "Authentication service unavailable",
    }
    assert downstream.called is False
    token_store.checkAPIToken.assert_called_once()