import functools
import json

import structlog

_node_logger = structlog.get_logger("pipeline.nodes")


def _log_node(fn):
    """Wrap a pipeline node to log its input state and output."""

    @functools.wraps(fn)
    async def wrapper(state):
        node_name = fn.__name__
        _node_logger.info(
            "node_start",
            node=node_name,
            input_state=json.loads(json.dumps(state, default=str)),
        )
        result = await fn(state)
        _node_logger.info(
            "node_end",
            node=node_name,
            output=json.loads(json.dumps(result, default=str)),
        )
        return result

    return wrapper


from pipeline.nodes.requirement_analyzer import requirement_analyzer as _requirement_analyzer
from pipeline.nodes.change_analyzer import change_analyzer as _change_analyzer
from pipeline.nodes.context_builder import context_builder as _context_builder
from pipeline.nodes.ux_ui_designer import ux_ui_designer as _ux_ui_designer
from pipeline.nodes.system_architect import system_architect as _system_architect
from pipeline.nodes.code_generator import code_generator as _code_generator
from pipeline.nodes.test_suite import test_suite as _test_suite
from pipeline.nodes.fix_loop import fix_loop as _fix_loop

requirement_analyzer = _log_node(_requirement_analyzer)
change_analyzer = _log_node(_change_analyzer)
context_builder = _log_node(_context_builder)
ux_ui_designer = _log_node(_ux_ui_designer)
system_architect = _log_node(_system_architect)
code_generator = _log_node(_code_generator)
test_suite = _log_node(_test_suite)
fix_loop = _log_node(_fix_loop)

__all__ = [
    "requirement_analyzer",
    "change_analyzer",
    "context_builder",
    "ux_ui_designer",
    "system_architect",
    "code_generator",
    "test_suite",
    "fix_loop",
]
