import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4
from typing import Annotated
from fastapi import FastAPI, Depends, Header, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import httpx
from . import db
from .config import settings
from .security import authenticate, Principal
from .service import Service

service = Service()
@asynccontextmanager
async def lifespan(app):
    db.init_db()
    yield

app = FastAPI(title="Secure Document ADK", version="0.1.0", lifespan=lifespan)
UI_DIR = Path(__file__).with_name("static")
app.mount("/assets", StaticFiles(directory=UI_DIR), name="assets")

@app.get("/", include_in_schema=False)
def workspace():
    return FileResponse(UI_DIR / "index.html", headers={
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    })

@app.get("/ui/config", include_in_schema=False)
def workspace_config():
    s = settings()
    return JSONResponse({
        "local_auth": s.auth_mode == "dev" and s.environment == "local",
        "agent_configured": bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in {"true", "1"}),
        "model": s.model,
        "max_upload_bytes": s.max_upload_bytes,
    }, headers={"Cache-Control": "no-store"})

def identity(authorization: Annotated[str | None, Header()] = None):
    return authenticate(authorization)
P = Annotated[Principal, Depends(identity)]

@app.exception_handler(httpx.HTTPError)
async def unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "A projection dependency is unavailable"})

class Upload(BaseModel):
    title: str = Field(min_length=1, max_length=200)
class Permissions(BaseModel):
    groups: list[str] = Field(max_length=50)
    revision: int = Field(ge=1)
class Query(BaseModel):
    query: str = Field(min_length=1, max_length=500)
class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=4000)

@app.get("/health/live")
def live(): return {"status": "up"}

@app.post("/v1/documents/upload-sessions", status_code=201)
def upload(body: Upload, p: P, idempotency_key: Annotated[str, Header(min_length=1, max_length=200)]):
    return service.create_upload(p, body.title, idempotency_key)

@app.put("/v1/documents/{ident}/content")
async def content(ident: str, request: Request, p: P):
    if not request.headers.get("content-type", "").startswith("text/plain"):
        raise HTTPException(415, "Only text/plain is implemented")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > settings().max_upload_bytes: raise HTTPException(413, "File too large")
    return await asyncio.to_thread(service.upload_bytes, p, ident, bytes(data))

@app.post("/v1/documents/{ident}/complete", status_code=202)
def complete(ident: str, p: P): return service.complete(p, ident)

@app.get("/v1/documents/{ident}")
def read(ident: str, p: P): return service.read(p, ident)

@app.put("/v1/documents/{ident}/permissions")
def permissions(ident: str, body: Permissions, p: P):
    return service.set_groups(p, ident, body.groups, body.revision)

@app.post("/v1/documents/{ident}/delete-proposals")
def delete_proposal(ident: str, p: P): return service.propose_delete(p, ident)

@app.post("/v1/approvals/{ident}/confirm")
def confirm(ident: str, p: P): return service.confirm_delete(p, ident)

@app.post("/v1/search")
def search(body: Query, p: P): return service.search(p, body.query)

@app.get("/v1/analytics/usage")
def usage(p: P, days: int = 7): return service.usage(p, days)

@app.get("/v1/operations/reconciliation")
def reconcile(p: P): return service.reconciliation(p)

@app.post("/v1/agent/runs")
async def chat(body: Chat, p: P):
    from google.adk.runners import Runner
    from google.adk.sessions import DatabaseSessionService
    from google.adk.agents.run_config import RunConfig
    from google.genai import types
    from .agents import build_agent
    # Fresh conversation per run avoids replaying revoked document content from chat history.
    # Session persistence is NOT an exactly-once durable workflow engine.
    run_id = str(uuid4())
    sessions = DatabaseSessionService(db_url=settings().adk_database_url)
    owner = p.tenant + ":" + p.subject
    await sessions.create_session(app_name="document_platform", user_id=owner, session_id=run_id)
    runner = Runner(app_name="document_platform", agent=build_agent(p, service, run_id), session_service=sessions)
    answer = ""
    try:
        async with asyncio.timeout(90):
            async for event in runner.run_async(user_id=owner, session_id=run_id,
                new_message=types.Content(role="user", parts=[types.Part(text=body.message)]),
                run_config=RunConfig(max_llm_calls=settings().max_model_calls)):
                if event.is_final_response() and event.author == "document_orchestrator" and event.content:
                    answer = "".join(part.text for part in event.content.parts if part.text)
    except TimeoutError:
        raise HTTPException(504, "Agent run timed out; inspect document state before retrying mutations") from None
    except Exception:
        raise HTTPException(502, "Agent provider/runtime failed; inspect run state before retrying") from None
    finally:
        await sessions.close()
    return {"run_id": run_id, "answer": answer or "No final answer produced; inspect tool results before retrying."}
