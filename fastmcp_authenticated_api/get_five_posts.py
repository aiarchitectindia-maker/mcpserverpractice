import asyncio
import json

from fastmcp import Client
from server import mcp


async def retrieve_five_posts() -> None:
    async with Client(mcp) as client:
        result = await client.call_tool("get_posts", {"limit": 50})

    if result.is_error:
        raise RuntimeError(f"MCP get_posts failed: {result}")

    posts = result.data
    if not isinstance(posts, list) or len(posts) != 5:
        raise RuntimeError(f"Expected 5 posts, received: {posts}")

    for number, post in enumerate(posts, start=1):
        print(f"Post {number}:")
        print(json.dumps(post, indent=2))


if __name__ == "__main__":
    asyncio.run(retrieve_five_posts())
