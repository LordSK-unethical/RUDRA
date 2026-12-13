# Agent Interface

Contract (`src/rudra/agents/interfaces.py`): an agent has an identity
(`agent_id`, optional `generation_id`/parent in `AgentIdentifier`), and
must implement:

- `reset(seed=None)` — episode-local reset; seed for reproducibility.
- `act(observation: MarketObservation) -> TradingAction` — return a
  *request*. The env/execution layer may reject it (risk, hedging rule).
- `serialize_state() -> AgentState` / `restore_state(state)` — JSON-safe
  dict round-trip (`state_dict`/`load_state_dict` helpers provided).

The interface says nothing about *how* the agent learns: neural, RL,
evolutionary, or other implementations plug in without framework changes.
Agents must not import database/execution internals (architecture test),
must not access accounts/brokers, and must not bypass risk validation.

`tests/fixtures/dummy_agent.py::DummyAgent` is an infrastructure test
fixture that always returns `NO_OP`; it is not a policy.

Registration: `AgentRegistry.register(name, factory)` / `.create(name, **kw)`
— explicit, in-process; no dynamic/auto discovery.
