from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import os
import httpx
from typing import Dict, List
import json
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi import FastAPI, Response
import time

MODEL_NAME = "mistralai/mistral-7b-instruct"
OPENROUTER_API_KEY = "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"

app = FastAPI(
    title="gpt-adapter",
    openapi_tags=[{"name": "gpt-adapter", "description": "Endpoints for GPT adapter"}]
)

# Store conversations in memory (in production will database)
conversations: Dict[str, List[dict]] = {}

class ChatRequest(BaseModel):
    message: str
    conversation_id: str = "default"  # Default ID or use session/user ID

app = FastAPI(docs_url=None)  # disable default docs

@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html():
    html_response = get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title="gpt-adapter"
    )
    html = html_response.body.decode()

    # Customize HTML
    custom_button = '<a href="https://example.com/docs" target="_blank" class="my-custom-button">Custom Docs</a>'
    html = html.replace(
        '</head>',
        '<style>.my-custom-button { color: #fff; background-color: #007BFF; padding: 10px 20px; border-radius: 5px; text-decoration: none; }</style></head>'
    )
    html = html.replace('</head>', custom_button + '</head>')

    return Response(content=html, media_type="text/html")

@app.post("/chat", tags=["gpt-adapter"])
async def chat(req: ChatRequest, request: Request):
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": f"{request.base_url}",  # Required by OpenRouter
        "X-Title": "English Masterclass App"  # Required by OpenRouter
    }

    # Initialize conversation if it doesn't exist
    if req.conversation_id not in conversations:
        conversations[req.conversation_id] = []

    # Add new user message to conversation history
    conversations[req.conversation_id].append({
        "role": "user",
        "content": req.message
    })

    payload = {
        "model": MODEL_NAME,
        "messages": conversations[req.conversation_id]
    }

    print("\n--- GPT Request Payload ---")
    print(payload)

    async with httpx.AsyncClient() as client:
        try:
            res = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                json=payload,
                headers=headers
            )
            res.raise_for_status()
            response_data = res.json()
            
            # Add assistant response to conversation history
            assistant_response = response_data["choices"][0]["message"]["content"]
            conversations[req.conversation_id].append({
                "role": "assistant",
                "content": assistant_response
            })

            print("\n--- GPT Raw Response ---")
            print(response_data)
            
            return {
                "response": assistant_response,
                "conversation_id": req.conversation_id
            }
        except httpx.HTTPStatusError as e:
            raise HTTPException(
                status_code=e.response.status_code,
                detail=f"HTTP error: {e.response.text}"
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
        
@app.post("/chat-stream", tags=["gpt-adapter"])
async def chat_stream(req: ChatRequest, request: Request):
    if req.conversation_id not in conversations:
        conversations[req.conversation_id] = []

    conversations[req.conversation_id].append({"role": "user", "content": req.message})

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": str(request.base_url),
        "X-Title": "English Masterclass App"
    }

    payload = {
        "model": MODEL_NAME,
        "messages": conversations[req.conversation_id],
        "stream": True
    }

    async def event_stream():
        full_response = ""
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream(
                    "POST",
                    "https://openrouter.ai/api/v1/chat/completions",
                    json=payload,
                    headers=headers
                ) as response:
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            data = line[len("data: "):]
                            if data.strip() == "[DONE]":
                                break
                            try:
                                json_data = json.loads(data)
                                delta = json_data.get("choices", [{}])[0].get("delta", {}).get("content")
                                if delta:
                                    full_response += delta
                                    # ✅ Proper SSE format
                                    yield f"data: {delta}\n\n"
                            except json.JSONDecodeError:
                                continue
            conversations[req.conversation_id].append(
                {"role": "assistant", "content": full_response}
            )
            # Send a final DONE event
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: [ERROR]: {str(e)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")

