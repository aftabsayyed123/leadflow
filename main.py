import logging
import os
import secrets
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, RedirectResponse
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from llm import llm_mode
from logging_setup import setup_logging
from models import LeadInput
from pipeline import build_graph, run_lead
from store import LeadStore
from usage import start_request_usage

VERSION = "3.1.1"
setup_logging(os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("leadflow.api")
LEAD_ID_PATTERN = r"^[a-f0-9-]{36}$"


def status_for(result: dict) -> str:
    """Turns a graph result into one word a dashboard or n8n can branch on."""
    if "__interrupt__" in result:
        return "awaiting_approval"
    if result.get("flagged") or result.get("qualification") is None:
        return "needs_review"
    decision = result.get("decision")
    if decision:
        return "contacted" if decision["action"] in ("approve", "edit") else "rejected"
    if result.get("crm") and "nurture" in result.get("trace", []):
        return "nurture"
    return "closed"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_path = Path(os.getenv("DB_PATH", "data/leadflow.sqlite"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    app.state.graph = build_graph(SqliteSaver(conn))
    app.state.store = LeadStore(conn)
    logger.info("startup", extra={"version": VERSION, "llm_mode": llm_mode()})
    yield
    conn.close()


# Behind Caddy at /leadflow/ the prefix is stripped; root_path makes /docs load the right openapi.json
ROOT_PATH = os.getenv("ROOT_PATH", "")
app = FastAPI(title="LeadFlow", version=VERSION, lifespan=lifespan, root_path=ROOT_PATH)


@app.middleware("http")
async def request_log(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    usage = start_request_usage()
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info("request", extra={
        "request_id": request_id, "method": request.method, "path": request.url.path,
        "status": response.status_code, "ms": round((time.perf_counter() - started) * 1000), **usage,
    })
    return response


def verify_api_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = os.getenv("LEADFLOW_API_KEY")
    if not expected:
        raise HTTPException(status_code=500, detail="Server is missing LEADFLOW_API_KEY")
    if x_api_key is None or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


class ReviewDecision(BaseModel):
    action: Literal["approve", "edit", "reject"]
    subject: str | None = Field(default=None, max_length=80)
    body: str | None = Field(default=None, max_length=1500)
    reviewer: str = Field(default="", max_length=80)


def summary(lead_id: str, result: dict, status: str) -> dict:
    return {
        "lead_id": lead_id,
        "status": status,
        "qualification": result.get("qualification"),
        "company": (result.get("research") or {}).get("company"),
        "draft": result.get("draft") if status == "awaiting_approval" else None,
        "draft_problems": result.get("draft_problems", []) if status == "awaiting_approval" else [],
        "crm": result.get("crm"),
        "path": result.get("trace", []),
    }


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse(f"{ROOT_PATH}/ui")


@app.get("/health")
def health():
    return {"status": "ok", "version": VERSION, "llm_mode": llm_mode()}


@app.post("/leads", dependencies=[Depends(verify_api_key)])
def create_lead(lead: LeadInput, request: Request):
    lead_id = str(uuid.uuid4())
    result = run_lead(lead, lead_id=lead_id, app_graph=request.app.state.graph)
    status = status_for(result)
    qualification = result.get("qualification") or {}
    request.app.state.store.save(lead_id, lead.name, lead.email, qualification.get("tier"), qualification.get("score"), status)
    logger.info("lead_processed", extra={"lead_id": lead_id, "status": status, "tier": qualification.get("tier")})
    return summary(lead_id, result, status)


@app.get("/leads", dependencies=[Depends(verify_api_key)])
def recent_leads(request: Request):
    return {"leads": request.app.state.store.recent()}


@app.get("/ui", include_in_schema=False)
def ui():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/reviews", dependencies=[Depends(verify_api_key)])
def list_reviews(request: Request):
    return {"pending": request.app.state.store.by_status("awaiting_approval")}


def config_for(lead_id: str) -> dict:
    return {"configurable": {"thread_id": lead_id}}


@app.get("/reviews/{lead_id}", dependencies=[Depends(verify_api_key)])
def get_review(request: Request, lead_id: str = PathParam(pattern=LEAD_ID_PATTERN)):
    snapshot = request.app.state.graph.get_state(config_for(lead_id))
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Lead not found")
    status = "awaiting_approval" if snapshot.next == ("approval",) else request.app.state.store.get(lead_id)["status"]
    values = dict(snapshot.values)
    return summary(lead_id, values | ({"__interrupt__": True} if status == "awaiting_approval" else {}), status) | {
        "lead": values["lead"]}


@app.post("/reviews/{lead_id}", dependencies=[Depends(verify_api_key)])
def submit_review(decision: ReviewDecision, request: Request, lead_id: str = PathParam(pattern=LEAD_ID_PATTERN)):
    graph = request.app.state.graph
    snapshot = graph.get_state(config_for(lead_id))
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Lead not found")
    if snapshot.next != ("approval",):
        raise HTTPException(status_code=409, detail="This lead is not waiting for approval")
    result = graph.invoke(Command(resume=decision.model_dump()), config_for(lead_id))
    status = status_for(result)
    request.app.state.store.set_status(lead_id, status)
    logger.info("review_submitted", extra={"lead_id": lead_id, "action": result["decision"]["action"]})
    return summary(lead_id, result, status)
