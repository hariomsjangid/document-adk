from google.adk.tools.function_tool import FunctionTool
from doc_platform.agents import build_agent
from doc_platform.security import Principal
from doc_platform.service import Service

def test_adk_agent_tool_schemas_do_not_accept_identity():
    p = Principal("tenant-a", "alice", frozenset({"reader"}))
    root = build_agent(p, Service(), "run-test")
    assert len(root.tools) == 4
    for delegation in root.tools:
        for fn in delegation.agent.tools:
            declaration = FunctionTool(fn)._get_declaration()
            schema = declaration.model_dump_json()
            assert 'tenant_id' not in schema and 'user_id' not in schema
            assert 'confirm_delete' not in declaration.name

async def test_persistent_adk_session(tmp_path):
    from google.adk.sessions import DatabaseSessionService
    url = "sqlite+aiosqlite:///" + str(tmp_path / "adk.db")
    sessions = DatabaseSessionService(db_url=url)
    await sessions.create_session(app_name="test", user_id="tenant-a:alice", session_id="run1")
    got = await sessions.get_session(app_name="test", user_id="tenant-a:alice", session_id="run1")
    assert got.id == "run1"
    assert await sessions.get_session(app_name="test", user_id="tenant-b:alice", session_id="run1") is None

    await sessions.close()

async def test_real_adk_runner_delegates_and_executes_bound_tool(tmp_path):
    """Real ADK runtime and tool dispatch; scripted model, no external LLM."""
    from google.adk.models.base_llm import BaseLlm
    from google.adk.models.llm_response import LlmResponse
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.agents.run_config import RunConfig
    from google.genai import types
    from pydantic import PrivateAttr

    class Scripted(BaseLlm):
        name_to_call: str
        call_arguments: dict
        _calls: int = PrivateAttr(default=0)
        async def generate_content_async(self, llm_request, stream=False):
            self._calls += 1
            if self._calls == 1:
                content = types.Content(role="model", parts=[types.Part(function_call=types.FunctionCall(
                    name=self.name_to_call, args=self.call_arguments))])
            else:
                content = types.Content(role="model", parts=[types.Part(text="Verified document d1 revision 2")])
            yield LlmResponse(content=content, turn_complete=True)

    class FakeService:
        seen = None
        def read(self, principal, ident):
            self.seen = (principal.tenant, principal.subject, ident)
            return {"document_id":ident, "revision":2, "text":"evidence"}
    service = FakeService()
    principal = Principal("tenant-a", "alice", frozenset({"reader"}))
    root = build_agent(principal, service, "run-scripted")
    root.model = Scripted(model="scripted-root", name_to_call="document_agent", call_arguments={"request":"read d1"})
    root.tools[0].agent.model = Scripted(model="scripted-doc", name_to_call="read_document", call_arguments={"document_id":"d1"})
    sessions = InMemorySessionService()
    await sessions.create_session(app_name="test", user_id="a", session_id="s")
    runner = Runner(app_name="test", agent=root, session_service=sessions)
    events = [e async for e in runner.run_async(user_id="a", session_id="s",
        new_message=types.Content(role="user", parts=[types.Part(text="read d1")]),
        run_config=RunConfig(max_llm_calls=8))]
    assert service.seen == ("tenant-a", "alice", "d1")
    assert any(e.is_final_response() and e.author == "document_orchestrator" for e in events)
