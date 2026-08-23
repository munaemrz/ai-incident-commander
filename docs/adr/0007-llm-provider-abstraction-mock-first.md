# ADR-0007: LLM provider abstraction, developed mock-first

## Status

Accepted

## Context

Every agent's "reasoning" step needs some way to get a model completion.
Building directly against one vendor's SDK from day one means: every test
run either costs money or needs a live API key, non-determinism (the same
evidence can yield different hypotheses across runs, making tests flaky by
construction), no reliable way to exercise failure paths (timeouts,
malformed structured output) on demand, and a hard dependency on network
access just to run `make check` or `make demo`.

## Alternatives considered

1. **Build against one real provider first**, add an abstraction layer
   later if a second provider is ever needed.
2. **Provider abstraction from the start, developed mock-first**:
   `aic.llm.base.LLMProvider` defines `generate`/`generate_structured`/
   `healthcheck`; `MockLLMProvider` is the only implementation the test
   suite and `make demo` ever exercise; `OpenAIProvider`/`AnthropicProvider`
   exist as real, complete implementations but are wired, not verified, by
   CI.

## Decision

Option 2. `LLMProvider.generate_structured` returns a schema-validated
Pydantic instance (never a raw string a caller has to parse), so every
agent works with typed data regardless of which provider answered it.
`MockLLMProvider` dispatches by the requested response-model type to a
registered handler function — the handler receives a plain `context` dict
(the same structured data that was also serialized into the prompt text)
and returns a valid instance directly, rather than the mock having to
re-parse its own prompt. The handlers that give the mock's structured
responses actual investigative logic (correlating deployment timing with
metric/log/trace evidence) live in `aic.agents.demo_reasoning` — kept
separate from the generic dispatch mechanism in `aic.llm.mock`, since one
is reusable machinery and the other is scenario-specific.

## Rationale

`context` as a mock-only channel is the one place this abstraction is
intentionally leaky, and it's worth being explicit about why that isn't
a real leak: a real provider *never* receives `context` — everything it
needs is already text inside `prompt`, exactly like a real deployment. The
mock receiving the same information structurally, instead of re-deriving
it by parsing its own prompt string, is a testing convenience, not a
different contract — an agent's code calling `generate_structured` doesn't
know or care whether the provider is real or mock; it always gets back
`(T, LLMUsage)`.

Building the mock's handlers to do genuine correlation (not just return a
canned fixed hypothesis) matters specifically because of feedback on this
project's intro post: a ranked hypothesis list has to be checkable, not
just plausible-looking. A hardcoded "the answer is always X" mock would
make every investigation test pass without the graph, the evidence
aggregation, or the ranking logic actually being exercised meaningfully —
the mock has to behave enough like a reasoning process (given different
evidence, it reaches different, evidence-grounded conclusions) for tests
against it to mean anything.

## Consequences

- `OpenAIProvider`/`AnthropicProvider` are real, non-trivial
  implementations (Structured Outputs for OpenAI, forced tool-use for
  Anthropic) but are unverified against a live API by this project's CI —
  a known, accepted gap until there's a reason (and a budget) to run
  scheduled live-provider smoke tests.
- Every new agent capability that needs LLM reasoning requires a mock
  handler before it can be tested — more upfront work than "just call the
  API and eyeball the output," which is the point: it forces the
  evidence-in/hypothesis-out contract to be explicit and testable from the
  start.
