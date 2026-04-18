# llm — LLM Client & Prompts

This module handles all communication with LLM models via OpenRouter.

---

## `llm_client.py`

`LLMClient` wraps the OpenRouter API with a **cost cascade**: it tries the
cheapest model first and escalates to more expensive ones on failure or when
the output doesn't meet quality expectations.

### Key methods

```python
client.complete(messages, temperature, max_tokens)
    # Raw completion — returns (response_text, model_used)

client.complete_with_prompt(prompt_file, user_content, task, ...)
    # Loads a system prompt from llm/prompts/<prompt_file>,
    # combines with user_content, returns (response_text, model_used)
```

### Cascade behaviour

The cascade is defined in `list.json`. Each task has a default starting model.
If that model returns invalid JSON or the output fails validation, the client
retries with the next model up. If all 4 models fail, an exception is raised.

---

## `list.json`

Defines the model list and per-task defaults.

```json
{
  "models": [ ... ],
  "task_defaults": {
    "universal_cv":  "anthropic/claude-haiku-4-5",
    "role_cv":       "google/gemini-2.0-flash-001",
    ...
  }
}
```

To change which model handles a task, edit `task_defaults`. To add a new model,
add it to the `models` array. Models are tried in `tier` order (1 = cheapest).

---

## `prompts/`

System prompts for each LLM task. These are loaded at runtime by `LLMClient`.

| File | Task |
|------|------|
| `universal_cv.md` | Write the Universal CV from raw notes |
| `category_cv.md` | Rewrite Universal CV for a specific job category |
| `cv_standards.md` | Research hiring standards per category |
| `cv_verifier.md` | Cross-check generated CV against raw notes |
| `cv_extraction.md` | Parse old CV text → structured JSON |
| `profile_enricher.md` | Synthesise all profile data → enriched JSON |

### Editing prompts

The prompts are plain Markdown. Edit them to tune the LLM's output style,
add constraints, or change the JSON schema. Key rules already embedded:

- **No hallucination**: only include facts from the source material
- **No invented metrics**: no percentages, uptime, or team sizes unless in the notes
- **No banned words**: "architected", "leveraged", "spearheaded", etc. are forbidden
- **Job title preservation**: titles are copied exactly from the source
- **Skills schema**: only allowed keys for the skills section (prevents extra sub-categories
  that the HTML template doesn't render)

---

## API key

Set your OpenRouter key in `api_keys/keys.json` (copy from `keys.json.example`).
The key can also be passed via the `OPENROUTER_API_KEY` environment variable —
useful for CI or Docker deployments where you don't want a file on disk.
