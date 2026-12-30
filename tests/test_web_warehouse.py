"""Check that the demo survives the death of its MCP server. Needs the warehouse."""

import asyncio
import os
import signal
import subprocess
from contextlib import asynccontextmanager

import pytest

import agent
from web.warehouse import Warehouse, WarehouseLost


@asynccontextmanager
async def running_warehouse():
    warehouse = Warehouse(agent.server_parameters())
    task = asyncio.create_task(warehouse.run())
    try:
        yield warehouse
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def server_pids():
    """Return the MCP servers started by this test process."""
    found = subprocess.run(
        ["pgrep", "-P", str(os.getpid()), "-f", "server.py"],
        capture_output=True,
        text=True,
    )
    return [int(pid) for pid in found.stdout.split()]


@pytest.mark.warehouse
def test_works_like_an_mcp_client():
    async def run():
        async with running_warehouse() as warehouse:
            tools = (await warehouse.list_tools()).tools
            assert len(tools) == 3
            result = await warehouse.call_tool("run_query", {"sql": "SELECT 1 AS n"})
            assert result.structured_content["rows"] == [[1]]

    asyncio.run(run())


@pytest.mark.warehouse
def test_recovers_after_the_server_is_killed():
    async def run():
        async with running_warehouse() as warehouse:
            await warehouse.list_tools()
            slow = asyncio.create_task(
                warehouse.call_tool("run_query", {"sql": "SELECT pg_sleep(3)"})
            )
            await asyncio.sleep(0.3)
            (pid,) = server_pids()
            os.kill(pid, signal.SIGKILL)
            with pytest.raises(WarehouseLost):
                await slow

            async with asyncio.timeout(5):
                result = await warehouse.call_tool("run_query", {"sql": "SELECT 1"})
            assert result.is_error is False
            assert server_pids() != [pid]

    asyncio.run(run())


def test_gives_up_when_there_is_no_server(monkeypatch):
    monkeypatch.setattr("web.warehouse.WAIT_FOR_SERVER", 0.1)

    async def run():
        warehouse = Warehouse(agent.server_parameters())  # never started
        with pytest.raises(WarehouseLost):
            await warehouse.list_tools()

    asyncio.run(run())
