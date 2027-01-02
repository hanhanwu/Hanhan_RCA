"""Server settings, and the only place that branches on the environment.

`PARLANT_ENV` selects it: development (the default), test, or production.
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

import litellm
import parlant.sdk as p
import services
from rca.verification import runtime as corrections
from dotenv import dotenv_values, load_dotenv
from domains.disputes.service import DisputesAPI, FakeDisputes
from domains.orders.service import FakeOrders, OrdersAPI
from runtime_tracing import RuntimeTracing, install_hooks


EMBEDDING_DIMENSIONS = {
    "BAAI/bge-base-en-v1.5": 768,
    "Qwen/Qwen3-Embedding-8B": 4096,
}


def deployment_role() -> str | None:
    """Keep the local simulation independent of real service adapters."""
    role = os.getenv("RETAIL_DEPLOYMENT")
    if role is None:
        return None
    if role not in ("prod", "sandbox"):
        raise RuntimeError("RETAIL_DEPLOYMENT must be prod or sandbox")
    fixture = role == "sandbox" and os.getenv("RETAIL_EXPERIMENT") == "1"
    if os.getenv("PARLANT_ENV") != ("test" if fixture else "development"):
        raise RuntimeError("Simulated deployments require development mode except sandbox fixtures")
    if role == "prod" and any(os.getenv(k) == "1" for k in ("RETAIL_EXPERIMENT", "RETAIL_TRACE")):
        raise RuntimeError("Experiment and debug tracing flags are forbidden in simulated PROD")
    if not all(os.getenv(k) for k in ("PARLANT_ADMIN_API_KEY", "PARLANT_CUSTOMER_JWT_SECRET")):
        raise RuntimeError("Set deployment-specific admin and customer secrets")
    return role


@asynccontextmanager
async def create_server() -> AsyncIterator[p.Server]:
    """Build the server for the current environment."""
    demo_dir = Path(__file__).resolve().parent
    role = deployment_role()
    corrections.configure(os.getenv("RETAIL_PROGRAMS"), role)
    root_env = {}
    if role is None:
        load_dotenv(demo_dir / ".env")
        root_env = dotenv_values(demo_dir.parents[1] / ".env")

    api_key = (
        os.getenv("DEEPINFRA_API_KEY")
        or os.getenv("deepinfra_api_key")
        or root_env.get("DEEPINFRA_API_KEY")
        or root_env.get("deepinfra_api_key")
    )
    if not api_key:
        raise RuntimeError("Set DEEPINFRA_API_KEY or deepinfra_api_key for the retail-store demo.")
    os.environ["DEEPINFRA_API_KEY"] = api_key

    llm_model = os.getenv("LLM_MODEL") or root_env.get("LLM_MODEL")
    if not llm_model:
        raise RuntimeError("Set LLM_MODEL to a DeepInfra chat model ID.")
    embedding_model = (
        os.getenv("EMBEDDING_MODEL")
        or root_env.get("EMBEDDING_MODEL")
        or "BAAI/bge-base-en-v1.5"
    ).removeprefix("deepinfra/")
    if embedding_model not in EMBEDDING_DIMENSIONS:
        raise RuntimeError(f"Choose an EMBEDDING_MODEL from {', '.join(EMBEDDING_DIMENSIONS)}.")

    # LiteLLM handles DeepInfra chat. Use DeepInfra's OpenAI-compatible
    # endpoint for the embedding route, which LiteLLM does not dispatch.
    os.environ["OPENAI_API_BASE"] = "https://api.deepinfra.com/v1/openai"
    # Parlant needs the native vector size before the first request. LiteLLM
    # drops the dimensions parameter on the wire for these model identifiers.
    litellm.drop_params = True
    chat = p.ModelConfig(f"litellm:deepinfra/{llm_model.removeprefix('deepinfra/')}")
    embeddings = p.ModelConfig(
        f"litellm:openai/{embedding_model}",
        args={
            "api_key": p.SecretValue(api_key),
            "dimensions": EMBEDDING_DIMENSIONS[embedding_model],
        },
    )

    react = chat
    if corrections.active.programs:
        from rca.verification.react import STAGES, provider

        if STAGES.intersection(corrections.active.programs):
            react = p.ModelConfig(provider(chat.model.split(":", 1)[1], corrections.active.programs))

    environment = p.resolve_environment()
    services.use(_services_for(environment))
    tracing = (
        RuntimeTracing().recording()
        if environment is not p.Environment.PRODUCTION and os.getenv("RETAIL_TRACE") == "1"
        else nullcontext()
    )
    with tracing as runtime:
        async with p.Server(
            hot_reload=role is None and os.getenv("RETAIL_EXPERIMENT") != "1",
            models={
                "*": "litellm",
                "react": react,
                "matching.*": chat,
                "review.*": chat,
                "indexing": chat,
                "indexing.*": chat,
                "compaction": chat,
                "tokenizer": chat,
                "embedding": embeddings,
                "embedding.*": embeddings,
            },
            log_level=p.LogLevel.DEBUG,
            auth=_auth(),
            configure_container=runtime.configure if runtime else None,
            initialize_container=install_hooks if runtime else None,
        ) as server:
            yield server


def _auth() -> p.AuthConfig | None:
    """Who may talk to the agent: guests, and customers your site signs in.

    Orders are the customer's own, so the order tools ask a guest to sign in
    first. Parlant doesn't sign anyone in: your site's backend does, and hands
    the widget a short-lived customer token signed with
    PARLANT_CUSTOMER_JWT_SECRET (`sub` is the customer's id, `scope` what they
    allowed). Parlant only verifies it. Without the secret, the server runs
    open for development and nobody can sign in.
    """
    if not os.environ.get("PARLANT_CUSTOMER_JWT_SECRET"):
        return None

    return p.AuthConfig(
        admin_api_key=os.environ["PARLANT_ADMIN_API_KEY"],
        customer_jwt_secret=os.environ["PARLANT_CUSTOMER_JWT_SECRET"],
        guest_token_secret=os.environ.get("PARLANT_GUEST_TOKEN_SECRET"),
        # Your site vouches for the customer, so the first sign-in creates them.
        auto_provision_customers=True,
    )


def _services_for(environment: p.Environment) -> services.Services:
    """The implementations this environment runs against.

    This example uses the fakes outside production so it runs with no backend
    and no credentials. A real project usually points development at a
    development instance of the service instead.
    """
    if environment is p.Environment.PRODUCTION:
        return services.Services(
            orders=OrdersAPI(os.environ["ORDERS_API_URL"]),
            disputes=DisputesAPI(os.environ["DISPUTES_API_URL"]),
        )

    return services.Services(orders=FakeOrders(), disputes=FakeDisputes())
