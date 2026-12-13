import argparse
import asyncio
import json

from fastmcp import Client


async def get_post(post_id: int) -> None:
    async with Client("http://127.0.0.1:8000/mcp") as client:
        result = await client.call_tool(
            "get_post_by_id",
            {"post_id": post_id},
        )

        if result.is_error:
            raise RuntimeError(str(result))

        print(json.dumps(result.data, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Get a post from the FastMCP authenticated API server."
    )
    parser.add_argument(
        "--post-id",
        type=int,
        default=1,
        help="Post ID to retrieve (default: 1)",
    )
    args = parser.parse_args()

    asyncio.run(get_post(args.post_id))


if __name__ == "__main__":
    main()
