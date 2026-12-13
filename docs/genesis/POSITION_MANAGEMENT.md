# Position Management

`GenesisPosition` lifecycle: `CREATED → OPEN → PARTIALLY_CLOSED → CLOSED`
(created/open are set atomically at execution). Each position carries its
own id (`pos_000001`, … deterministic per episode, never reused), entry
price/timestamp/step, initial & remaining quantities, SL/TP, mark price,
realised/unrealised P&L, entry/exit/total fees, exit price/timestamp,
closing reason, and a full `history` list (creation, partial closes,
SL/TP changes) preserved after closure.

**Accounting:** long gross = (exit − entry)·qty; short gross =
(entry − exit)·qty, per closed quantity. Partial closes realise P&L and
book that part's exit fee immediately; remaining quantity keeps its own
management state. No operation on one position reads/writes another's
SL/TP/status (creation-order slot mapping in observations is read-only).

**Excursions:** MFE/MAE are tracked from bar high/low extremes since
entry (currency terms on initial quantity). **Age:** steps since entry.

**Rules:** opposite-direction positions cannot coexist in one instrument
(the second open is rejected — closing first is the agent's explicit
choice); SL/TP side-validated against entry price; closed positions are
immutable (further updates raise `PositionError`, env records rejection).
