**Status:** draft — not published. Review before posting.

---

Spent this session laying the foundation for AI Incident Commander — the
project where specialized agents investigate production incidents and a
human has to approve anything that actually touches production. Repo
structure, domain models, Postgres schema, a FastAPI skeleton, a real
(if minimal) React frontend, CI. Not the interesting part of the build. The
interesting part was a bug that took me somewhere I didn't expect.

I containerized the API with a fairly standard multi-stage Dockerfile: build
the venv in one stage, copy just `.venv` into a slimmer final stage. Clean,
small image, textbook pattern.

It built fine. It ran fine. Then Alembic failed:

```
sh: 1: alembic: not found
```

Except `alembic` was right there — executable, correct permissions, on
`PATH`. I checked all three, twice. Everything said this should work.

The actual cause: `uv`'s console-script shims aren't portable. `.venv/bin/
alembic` isn't a self-contained binary — it's a tiny script whose first line
is a shebang pointing at the *exact absolute path* of the Python interpreter
that generated it. Mine said:

```
#!/build/.venv/bin/python
```

`/build` was the *builder* stage's directory. I'd copied `.venv` into
`/app` in the final stage — the directory, not the path baked into every
script inside it. The shebang still pointed at a path that existed nowhere
in the final image. `sh` reports a dead shebang target as "not found,"
which reads exactly like a `PATH` problem — so that's where I looked first,
and it cost me time checking things that were never wrong.

The fix wasn't a workaround. It was removing the split: build directly at
`/app` in one stage. There was no actual size or caching benefit from
separating the stages here — both were the same slim base image — so the
"textbook pattern" was pure cost with nothing to show for it. Sometimes the
right fix for a subtle bug is deleting the complexity that caused it, not
patching around it.

Also hit a live one: scaffolded the frontend with the latest Vite, which
turned out to default to a brand-new Rust-based bundler with a native-binary
resolution bug in this environment. Newest isn't always the right call for
something meant to just work when someone else clones it — dropped to the
last stable major and moved on.

Foundation's in place now: FastAPI + Postgres + Redis + a domain model where
a root-cause hypothesis with zero cited evidence literally cannot be
constructed — more on why that matters in a future post. Frontend and
backend talk to each other for real, verified in-browser, not just "the
tests pass."

Next: the tool layer — the boundary where agents stop being able to touch
infrastructure directly.

---

🚀 I'm currently exploring new opportunities. I'm open to fully remote roles
worldwide across AI/LLM Engineering, Senior/Lead Software Engineering, Full
Stack Engineering, and Technical Leadership. 10+ years across hands-on
development, architecture, and engineering leadership — particularly
interested in teams building production AI/agentic systems or scalable
backend platforms. If that's you, I'd be glad to connect.

#AIEngineering #LLMEngineering #Python #FastAPI #Docker #SoftwareEngineering
#SystemDesign #OpenToWork

---

**Suggested visual:** A simple before/after diagram of the Docker build: two
boxes side by side. Left labeled "Multi-stage (broken)" showing a `/build`
stage with `.venv` (shebang → `/build/.venv/bin/python`, in red) getting
copied into a `/app` final stage — arrow crossing out, red X, with the
`alembic: not found` error. Right labeled "Single-stage (fixed)" showing one
box building directly at `/app`, shebang → `/app/.venv/bin/python` in green,
checkmark. Clean, minimal, no photorealism — this reads better as a simple
technical diagram than a screenshot.

**Image generation prompt:** "A clean, minimal technical diagram in a dark
IDE-like color scheme (near-black background, soft blue and white text,
one red accent and one green accent), comparing two Docker build
approaches side by side. Left side titled 'Multi-stage (broken)': a box
labeled '/build stage' containing a small file icon labeled '.venv/bin/
alembic' with a red annotation 'shebang: /build/.venv/bin/python', an arrow
pointing to a second box labeled '/app final stage' with a red X and the
text 'alembic: not found'. Right side titled 'Single-stage (fixed)': one box
labeled '/app' containing the same file icon, green annotation 'shebang:
/app/.venv/bin/python', and a green checkmark. Flat vector style, monospace
font for code snippets, no photorealistic elements, presentation-diagram
aesthetic suitable for a technical LinkedIn post."
