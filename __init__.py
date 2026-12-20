"""Hermes plugin entry point, loaded as package hermes_plugins.<slug>."""


def register(ctx):
    # imported here so pytest can import this file without a parent package
    from .simple_pay import chat, cli, hooks, schemas, tools

    tools._getter = ctx.get_config
    policy = tools.config()["agent_policy"] != "strict"
    chat.loaded_policy = "relaxed" if policy else "strict"
    ctx.register_cli_command("simple-pay", "Stored-card payments", cli.setup, cli.handle)
    if hasattr(ctx, "register_command"):
        ctx.register_command("simplepay", chat.handle, args_hint="[status|cards|history|doctor]",
                             description="simple-pay status, cards, payment history and setup check")
    for name, handler in tools.HANDLERS.items():
        ctx.register_tool(name, "simple-pay", schemas.schemas(policy)[name], handler, emoji="💳")
    if policy and hasattr(ctx, "register_system_prompt_section"):  # newer Hermes only
        ctx.register_system_prompt_section("simple-pay.policy", schemas.POLICY)
    for hook in ("pre_tool_call", "post_approval_response", "transform_tool_result"):
        ctx.register_hook(hook, getattr(hooks, hook))
