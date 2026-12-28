"""Keep one MCP server running for the whole demo, and replace it if it dies.

A Warehouse has the two methods the agent uses, so it can stand in for an MCP
client. One shared server uses far less memory than one for each question.
"""

import asyncio
import logging

from mcp import Client, ConnectionClosedError

logger = logging.getLogger(__name__)

WAIT_FOR_SERVER = 5  # seconds
WAIT_FOR_REPLY = 15  # longer than the server's own query time limit
PAUSE_BEFORE_RESTART = 1


class WarehouseLost(Exception):
    """The MCP server stopped, or didn't reply in time."""


class Warehouse:
    def __init__(self, parameters):
        self.parameters = parameters  # how to start the MCP server
        self.client = None
        self.ready = asyncio.Event()  # set while there is a working client
        self.broken = asyncio.Event()  # set when that client must be replaced

    async def run(self):
        """Keep a server running. Start this as a background task."""
        while True:
            try:
                async with Client(self.parameters) as client:
                    self.client = client
                    self.broken.clear()
                    self.ready.set()
                    await self.broken.wait()
            except Exception:
                logger.exception("the MCP server failed")
            self.ready.clear()
            await asyncio.sleep(PAUSE_BEFORE_RESTART)

    async def list_tools(self):
        return await self.use(lambda client: client.list_tools())

    async def call_tool(self, name, arguments):
        return await self.use(lambda client: client.call_tool(name, arguments))

    async def use(self, action):
        """Run action with the current client, or raise WarehouseLost."""
        try:
            async with asyncio.timeout(WAIT_FOR_SERVER):
                await self.ready.wait()
        except TimeoutError:
            raise WarehouseLost("no MCP server is running") from None

        client = self.client
        try:
            async with asyncio.timeout(WAIT_FOR_REPLY):
                return await action(client)
        except (ConnectionClosedError, TimeoutError) as error:
            # Another call may have noticed first and already have a new client.
            if client is self.client:
                self.ready.clear()
                self.broken.set()
            raise WarehouseLost("the MCP server stopped replying") from error
