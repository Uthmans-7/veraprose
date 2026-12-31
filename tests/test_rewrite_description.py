from veraprose import pipeline
from veraprose.mcp_server import TOOLS


def test_rewrite_describes_review():
    assert "fact-locked" not in pipeline.__doc__.lower()
    rewrite = next(tool for tool in TOOLS if tool["name"] == "naturalize_prose")
    assert "fact-locked" not in rewrite["description"].lower()
    assert "review" in rewrite["description"].lower()
