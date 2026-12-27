"""Test fixtures: isolated SQLite database + temp storage, fictional PDFs only.

Environment is configured BEFORE importing the app so settings bind to the
test database/storage. Each test run starts from a clean database file.
"""

import os
import shutil
import tempfile
from contextlib import asynccontextmanager
import uuid

_TMP_DIR = tempfile.gettempdir()
_TEST_DB_PATH = os.path.join(_TMP_DIR, "pl_step3_test.db")
_TEST_STORAGE_DIR = os.path.join(_TMP_DIR, "pl_step3_storage")

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TEST_DB_PATH.replace(os.sep, '/')}"
os.environ["JWT_SECRET"] = "test-secret-for-step3-only"
os.environ["AUTH_RATE_LIMIT"] = "1000"
os.environ["STORAGE_ROOT"] = _TEST_STORAGE_DIR
os.environ["MAX_UPLOAD_MB"] = "10"

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.database.base import Base  # noqa: E402
from app.database.session import async_session, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture(scope="session", autouse=True)
async def prepare_database():
    db_path = _TEST_DB_PATH
    if os.path.exists(db_path):
        os.remove(db_path)
    shutil.rmtree(_TEST_STORAGE_DIR, ignore_errors=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()
    shutil.rmtree(_TEST_STORAGE_DIR, ignore_errors=True)


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def unique_email() -> str:
    return f"user-{uuid.uuid4().hex[:10]}@example.com"


async def register_user(client: AsyncClient, password: str = "test-password-123") -> dict:
    email = unique_email()
    resp = await client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "email": email,
        "password": password,
        "token": data["access_token"],
        "user_id": data["user"]["id"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


def pdf_bytes(tag: str = "") -> bytes:
    """Minimal REAL one-page PDF (Step 4 pipeline must be able to open it)."""
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), f"Fictional test policy document {tag}", fontsize=12)
    page.insert_text((72, 100), "Waiting period information is not included here.", fontsize=11)
    return doc.tobytes()


async def upload_pdf(client: AsyncClient, headers: dict, tag: str = "", filename: str = "policy.pdf") -> dict:
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": (filename, pdf_bytes(tag), "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@asynccontextmanager
async def mcp_memory_client(server):
    """mcp 2.x in-memory client session for a constructed MCPServer.

    Replaces mcp 1.x `create_connected_server_and_client_session`: runs the
    server's low-level protocol loop over memory streams in a task (which
    inherits the caller's contextvars, incl. the MCP auth context) and
    yields an initialized-ready ClientSession. Callers still invoke
    `await client.initialize()` themselves, matching the Step 11-13 pattern.
    """
    import asyncio as _asyncio

    from mcp import ClientSession
    from mcp.shared.memory import create_client_server_memory_streams

    lowlevel = server._lowlevel_server
    async with create_client_server_memory_streams() as (client_streams, server_streams):
        task = _asyncio.create_task(
            lowlevel.run(server_streams[0], server_streams[1],
                         lowlevel.create_initialization_options())
        )
        try:
            async with ClientSession(client_streams[0], client_streams[1]) as client:
                yield client
        finally:
            task.cancel()
            try:
                await task
            except (_asyncio.CancelledError, Exception):
                pass
