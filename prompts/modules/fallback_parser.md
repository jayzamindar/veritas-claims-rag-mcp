Strip all `<think>...</think>` reasoning blocks and markdown code fences before parsing JSON.
Validate the extracted JSON object strictly against the Pydantic v2 contract (`extra="forbid", frozen=True`).
On any schema violation or parsing failure, cascade immediately to the Tertiary Deterministic Heuristics Engine.
