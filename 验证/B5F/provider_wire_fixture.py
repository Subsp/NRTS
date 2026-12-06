"""Deterministic vendor wire replies. All model identifiers are mock data."""


def anthropic_reply(text, model=None, usage=None):
    return {"type":"message","model":model,"content":[{"type":"text","text":text}],
            "stop_reason":"end_turn","usage":usage}


def compatible_reply(text, model=None, usage=None):
    return {"model":model,"choices":[{"index":0,"message":{"content":text},"finish_reason":"stop"}],
            "usage":usage}


def responses_reply(text, model=None, usage=None):
    return {"status":"completed","model":model,"usage":usage,"output":[
        {"type":"message","role":"assistant","content":[{"type":"output_text","text":text}]}]}


def tool_blocks():
    return [
        {"type":"message_start","message":{"usage":{"input_tokens":3}}},
        {"type":"content_block_start","index":0,"content_block":{"type":"tool_use","id":"call-1","name":"nrts_tool_0","input":{}}},
        {"type":"content_block_delta","index":0,"delta":{"type":"input_json_delta","partial_json":'{"scope":'}},
        {"type":"content_block_delta","index":0,"delta":{"type":"input_json_delta","partial_json":'"fixture"}'}},
        {"type":"content_block_stop","index":0},
        {"type":"message_delta","delta":{"stop_reason":"tool_use"},"usage":{"output_tokens":6}},
        {"type":"message_stop"},
    ]
