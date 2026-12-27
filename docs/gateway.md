# The AI Gateway's interface

What callers, and whatever runs the AI Gateway, can rely on. [ADR 0016](adr/0016-write-our-own-ai-gateway.md) says why it works this way. Terms in capitals are defined in [CONTEXT.md](../CONTEXT.md).

## Routes

A caller sends its Gateway key where the Anthropic SDK puts an AI key: `Authorization: Bearer <key>`. `x-api-key` works too, which is what versions of the Python SDK before 2.0 send.

| Route | Who | Answers |
|---|---|---|
| `POST /v1/messages` | Every caller | Anthropic's answer |
| `GET /spending` | Every caller, about itself | `caller`, `spent_today_usd`, `daily_limit_usd` |
| `GET /order-attempts/{id}/cost` | The Publisher alone | `order_attempt_id`, `ai_calls`, `input_tokens`, `cache_write_tokens`, `cache_read_tokens`, `output_tokens`, `cost_usd` |
| `GET /health` | Anyone, with no key | `{"status": "ok"}` once it can take calls |

- Amounts of money are strings, such as `"0.0006"`, so that none is rounded.
- `input_tokens` leaves out the cached tokens. Add all four kinds for every token that was charged.
- An unknown Order Attempt ID costs nothing: `ai_calls` is 0. So does one from a Supplier that uses no AI.
- A call is recorded when Anthropic answers it. When an Order Attempt runs out of time, a call of its Supplier may still be in flight, and its cost is then recorded after the Publisher asked.

## When the Publisher asks

- It asks what each Order Attempt cost once it has ended, and saves the answer in its own database, in `order_attempt_costs`.
- A failed Order Attempt is asked about again an hour later, to catch a call that was in flight. A call recorded after that is missing from the Publisher's figure, but not from the AI Gateway's.
- While the AI Gateway cannot answer, the Publisher carries on with its Orders and asks again each time it works. No cost is lost, because the AI Gateway has the record.

## AI calls

Point the SDK at the AI Gateway, with the Gateway key as its `api_key`:

```python
client = anthropic.Anthropic(base_url="http://gateway:8000", api_key=gateway_key)
client.messages.create(..., extra_headers={"Order-Attempt-Id": attempt_id})
```

- **`Order-Attempt-Id`:** every Supplier Seat must send it, as letters, digits, `-` or `_`, up to 128 of them. QA and the Publisher need none, and any they send is ignored.
- **Model:** only `claude-haiku-5-5`, for now. A model is accepted once it has a price in `gateway/src/gateway/calls.py`.
- **Request fields:** `model`, `max_tokens`, `messages`, `system`, `stop_sequences`, `temperature`, `top_p`, `top_k`, `thinking`, `output_config`, `tools`, `tool_choice`, `cache_control` and `stream: false`. Anthropic itself may refuse some of these for some models.
- **Refused:** every other field, streaming, beta features, Anthropic's own tools (web search and the like), content at a URL or in an uploaded file, and a body over 4 MiB.
- **Length:** a `max_tokens` above `MAX_ANSWER_TOKENS` is refused, and nothing is sent or recorded.
- **One at a time:** each caller's calls take turns, so a second one waits for the first. A caller can pass its daily limit by one call.

## Errors

Errors have Anthropic's shape, so the SDK raises its usual classes.

A spent limit, whether the caller's or the workspace's, is always this, which the SDK raises as `anthropic.EnforcedSpendLimitReachedError` (a `RateLimitError`) without sending the call again:

```json
{"type": "error", "error": {"type": "rate_limit_error", "message": "The limit for AI calls is spent", "details": {"error_code": "enforced_spend_limit_reached"}}}
```

with status 429 and the header `x-should-retry: false`.

| Status | When |
|---|---|
| 400 | Something refused above, or no usable Order Attempt ID |
| 401 | Unknown Gateway key |
| 403 | Someone other than the Publisher asked for an Order Attempt's cost |
| 502, 504 | Anthropic could not be reached, did not answer in time, or refused the AI key |

Anthropic's other errors, such as a rate limit or an overload, reach the caller as they are. Running out of prepaid credits is one of them: it is not a spent limit.

## Who has a Gateway key

The Publisher, because it asks what Order Attempts cost, and the Supplier Seats for l and W. The l Supplier is given its key, and the Stand-in in the Supplier Seat for W is not. QA and each other Supplier Seat get one when they start to use AI. To give a caller one:

1. Add the secret in `mise.toml`, `compose.yaml`, `compose.production.yaml` and `scripts/deploy`, and its Keychain entry in [production.md](production.md#the-laptop-needs).
2. Give the AI Gateway `GATEWAY_KEY_<caller>_FILE` in `compose.yaml`.
3. For a Supplier Seat, add the AI Gateway to its network.
4. Give the caller the same secret. A Supplier reads where the AI Gateway is from `GATEWAY_URL`, and the file with its Gateway key from `GATEWAY_KEY_FILE`.

For the Supplier Seat for W, only step 4 is left.

## The development AI key

`mise run setup` and `mise run up` put a placeholder in `secrets/ai_key`, so that everything starts with no AI. AI calls then fail with status 502, so no Order for "l" succeeds, and a new database never gets a Published Greeting. To allow them, copy the key of the development workspace from the Claude Console, then run this in the repo's folder:

```sh
(umask 077; pbpaste | tr -d '[:space:]' >secrets/ai_key) && pbcopy </dev/null
```

It saves what you copied, then empties the clipboard. Then run `mise run down` and `mise run up`. Each checkout has its own `secrets/`, so a new worktree starts with the placeholder.

## Settings

Run it with `python -m gateway --host 0.0.0.0 --port 8000`. The defaults are `127.0.0.1` and `8000`. Run only one, because a caller's calls take turns in its memory.

| Variable | Holds |
|---|---|
| `AI_KEY_FILE` | A file with the AI key |
| `GATEWAY_KEY_<caller>_FILE` | A file with that caller's Gateway key. `<caller>` is `qa`, `publisher` or a Supplier Seat's Character, such as `GATEWAY_KEY_l_FILE`. Only these callers exist |
| `DAILY_LIMIT` | Each caller's daily limit in dollars: `0.03` in production and `1` in development |
| `DAILY_LIMIT_<caller>` | A different limit for one caller. Optional |
| `DATABASE_URL` | The AI Gateway's own database |
| `DATABASE_PASSWORD_FILE` | A file with its Database password |
| `MAX_ANSWER_TOKENS` | The longest answer. Optional, 4096 |
| `ANTHROPIC_URL` | Where to send AI calls. Optional, for tests |

It creates its table when it starts, and exits if Postgres cannot be reached then.
