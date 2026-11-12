import os

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

base_url = os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/"
key = os.environ.get("AZURE_OPENAI_KEY")
client = OpenAI(
    base_url=base_url,
    api_key=key
    or get_bearer_token_provider(
        DefaultAzureCredential(), "https://ai.azure.com/.default"
    ),
)
MODEL = os.environ["AZURE_OPENAI_CHAT_DEPLOYMENT"]

tools = [
    {
        "type": "function",
        "function": {
            "name": "find_files",
            "description": "Find files in the library by a natural-language description.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    }
]

stream = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": "תמצא לי את הקובץ על ההסעות"}],
    tools=tools,
    stream=True,
    max_completion_tokens=500,
    reasoning_effort="low",
)

calls = {}
for chunk in stream:
    if not chunk.choices:
        continue
    delta = chunk.choices[0].delta
    if delta.content:
        print(delta.content, end="", flush=True)
    for tc in delta.tool_calls or []:
        c = calls.setdefault(tc.index, {"name": "", "args": ""})
        if tc.function.name:
            c["name"] += tc.function.name
        if tc.function.arguments:
            c["args"] += tc.function.arguments
print()
print("tool calls:", calls)