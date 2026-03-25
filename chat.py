"""
Local LLM chat client that queries the TRASE MRI database via MCP.

Connects a local Ollama model to the MCP server, enabling natural language
queries against the MRI database.

Usage:
    python chat.py                          # default: qwen3:8b
    python chat.py --model qwen3:235b-a22b  # use a larger model
    python chat.py --think                  # show model's chain-of-thought
"""

import argparse
import asyncio
import json
import re
import sys

import ollama
from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters

# Path to MCP server
MCP_SERVER_CMD = sys.executable  # use same Python as this script
MCP_SERVER_SCRIPT = "mcp_server/server.py"

SYSTEM_PROMPT = """\
You are a research data assistant for the TRASE MRI database. You help users \
query multi-study MRI research data.

Available studies: VS, GRF, HCS20, CRF.
Available modalities: Structural, fMRI, DTI, MRS.
Subject IDs are only unique within a study.

Use the provided tools to answer questions. Always call tools to get data — \
do not make up results. When presenting results, be concise and use tables \
when appropriate.

Start by calling database_overview if the user asks a general question about \
what data is available.\
"""


def mcp_tools_to_ollama(mcp_tools):
    """Convert MCP tool definitions to Ollama function calling format."""
    ollama_tools = []
    for tool in mcp_tools:
        schema = tool.inputSchema or {"type": "object", "properties": {}}
        # Ollama expects 'required' to be present
        if "required" not in schema:
            schema["required"] = []
        ollama_tools.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": schema,
            },
        })
    return ollama_tools


async def run_chat(model: str, show_thinking: bool = False):
    """Main chat loop: user input → LLM → MCP tools → LLM → response."""

    server_params = StdioServerParameters(
        command=MCP_SERVER_CMD,
        args=[MCP_SERVER_SCRIPT],
    )

    print(f"Connecting to MCP server...")
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # Get available tools
            tools_result = await session.list_tools()
            mcp_tools = tools_result.tools
            ollama_tools = mcp_tools_to_ollama(mcp_tools)

            tool_names = [t.name for t in mcp_tools]
            print(f"Connected. {len(mcp_tools)} tools available: {', '.join(tool_names)}")
            print(f"Model: {model}")
            print(f"Type 'quit' or 'exit' to stop.\n")

            messages = [{"role": "system", "content": SYSTEM_PROMPT}]

            while True:
                try:
                    user_input = input("\033[1;36mYou:\033[0m ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nBye!")
                    break

                if not user_input:
                    continue
                if user_input.lower() in ("quit", "exit"):
                    print("Bye!")
                    break

                messages.append({"role": "user", "content": user_input})

                # Tool-calling loop: LLM may call tools multiple times
                while True:
                    response = ollama.chat(
                        model=model,
                        messages=messages,
                        tools=ollama_tools,
                    )

                    msg = response.message

                    # If no tool calls, we have the final answer
                    if not msg.tool_calls:
                        break

                    # Process each tool call
                    messages.append(msg.model_dump())

                    for tool_call in msg.tool_calls:
                        fn_name = tool_call.function.name
                        fn_args = tool_call.function.arguments

                        print(f"\033[1;33m  → {fn_name}({json.dumps(fn_args, separators=(',', ':'))})\033[0m")

                        try:
                            result = await session.call_tool(fn_name, fn_args)
                            # MCP returns content as a list of content objects
                            tool_output = ""
                            for content in result.content:
                                if hasattr(content, "text"):
                                    tool_output += content.text
                            if result.isError:
                                tool_output = f"Error: {tool_output}"
                        except Exception as e:
                            tool_output = f"Error calling tool: {e}"

                        # Truncate very long results to avoid context overflow
                        if len(tool_output) > 8000:
                            tool_output = tool_output[:8000] + "\n... (truncated)"

                        messages.append({
                            "role": "tool",
                            "content": tool_output,
                        })

                # Print the final response
                output = msg.content if show_thinking else strip_think_tags(msg.content)
                print(f"\n\033[1;32mAssistant:\033[0m {output}\n")
                messages.append({"role": "assistant", "content": msg.content})


def strip_think_tags(text):
    """Remove <think>...</think> chain-of-thought blocks from model output."""
    return re.sub(r"<think>[\s\S]*?</think>\s*", "", text)


def main():
    parser = argparse.ArgumentParser(description="Chat with TRASE MRI database via local LLM")
    parser.add_argument(
        "--model",
        default="qwen3:8b",
        help="Ollama model to use (default: qwen3:8b)",
    )
    parser.add_argument(
        "--think",
        action="store_true",
        help="Show model's chain-of-thought (default: hidden)",
    )
    args = parser.parse_args()

    asyncio.run(run_chat(args.model, show_thinking=args.think))


if __name__ == "__main__":
    main()
