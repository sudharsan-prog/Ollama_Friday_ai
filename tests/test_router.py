from app.router import AgentRouter


def test_router_routes_tools_before_llm():
    router = AgentRouter()

    assert router.classify("what time is it").name == "time"
    assert router.classify("calculate 12 + 8").name == "calculator"
    assert router.classify("search for Tamil news").name == "browser_search"
    assert router.classify("tell me a story").name == "llm"
