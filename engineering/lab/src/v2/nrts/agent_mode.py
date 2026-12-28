"""Desktop-only dialogue policy. The browser cannot select or downgrade a provider."""
from .kernel import require


DEFAULT = "codex"


def add_option(parser, *, default=DEFAULT):
    parser.add_argument("--agent", choices=(DEFAULT, "local"), default=default,
                        help="Codex online by default for project dialogue. "
                             "Use local explicitly for offline rules only.")


def create(mode=DEFAULT):
    if mode == "local":
        return None
    require(mode == DEFAULT, "agent.mode", "unknown dialogue provider")
    from .agent.provider import CodexProvider
    from .agent.session import LiveAgent
    # Discovery is local. Network access starts only on a user's agent request.
    # A missing executable must fail startup, not select a local responder.
    return LiveAgent(CodexProvider())


def check_label(agent):
    if agent is None:
        return "Explicit local rules only (offline)"
    return f"Provider executable found, model access not yet tested: {agent.provider.model} {agent.provider.effort}"
