# Lantern Lane: a detective game with agentic suspects and RAG

Someone swapped a priceless map for a fake. Search 110 documents, question suspects who lie and a witness who doesn't, break their stories with evidence, and prove who did it. Or have the game write you a new case.

**[Play the online demo](https://vedika-346.github.io/lantern-lane/)** (scripted replies, nothing to install)

![A short playthrough](docs/demo.gif)

*Recorded with scripted replies. With a language model connected, suspects write their own answers.*

## Screenshots

**Break a story with evidence.** Farid said he went for a walk. The door log says otherwise.

![Questioning Farid after showing him the door log](docs/interview.png)

**Find the power cut notice, and the street goes dark.**

| Before | After |
|---|---|
| ![The street with its windows lit](docs/street.png) | ![The same street in darkness](docs/power-cut.png) |

**Talk to a witness who has no reason to lie.**

<img src="docs/witness.png" alt="Questioning a witness" width="560">

**Spoilers:** `case_01.json`, `evaluate.py` and `test_detective.py` give away the first case. So does `docs/cases.json`.

## Play the full version

You need Python 3.9 or newer. There are no Python packages to install.

- **Windows:** double-click `play.bat`.
- **Mac or Linux:** run `python3 app.py`.

For real agents, install [Ollama](https://ollama.com), then run `ollama pull llama3.2:3b` and `ollama pull nomic-embed-text`. The game finds both by itself. Without them it uses scripted replies and keyword search. Any other OpenAI-compatible server works through `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` and `EMBED_MODEL`.

## How it works

```mermaid
flowchart LR
    Q[Your question] --> R[Retrieve this suspect's memories and past statements]
    R --> A{Suspect agent}
    A -- needs more --> R
    A -- drafts an answer --> C{Checker agent, optional}
    C -- rejected, with a reason --> A
    C -- approved --> P[Reply]
```

- **Private RAG memory.** Each suspect has a separate store, so none can retrieve another's secrets. A test checks every prompt for this.
- **Suspect agent.** It decides whether to search its memory again or answer, and writes its own lies, dodges and denials.
- **Checker agent (optional).** It rejects drafts that confess or contradict earlier statements. Small models raise false alarms, so each complaint is verified before it counts: code checks a quoted confession, and a second, simpler question confirms a contradiction. The suspect gets the reason and tries again.
- **Hybrid search.** BM25 keyword ranking and embedding ranking are merged with reciprocal rank fusion.
- **Case writer and solver.** An LLM invents the setting, and code builds the clues around it. A rule-based solver throws out any draft that doesn't point to exactly one thief.
- **Fallbacks.** If a model fails or returns something unusable, the game carries on with a scripted reply.

Turn on "Show their thinking" in the game to watch the agents work.

## Results

<!-- results:start -->
### Search: can it find the right clue among 110 documents?

Clue in the top 5 results, for 10 queries that share words with the clue and 10 reworded to avoid them.

| Method | Same words | Reworded | MRR, reworded |
|---|---|---|---|
| Keywords (BM25) | 10/10 | 1/10 | 0.10 |
| Embeddings (nomic-embed-text) | 10/10 | 6/10 | 0.54 |
| Hybrid (both), used in the game | 10/10 | 5/10 | 0.47 |

### Interrogations: does the checker agent help?

Model: llama3.2:3b on a laptop. Five rounds each way, asking three suspects the same scripted questions.

| Measure | Without checker | With checker |
|---|---|---|
| Replies tested | 135 | 135 |
| Secrets leaked (95% interval) | 0.7% (0-4%) | 1.5% (0-5%) |
| Alibi changed when asked again | 1/15 | 3/15 |
| Fell back to a scripted reply | 2.2% | 3.7% |
| Typical round of 27 replies (median) | 1.8 min | 3.1 min |

**Finding:** the checker showed no measurable benefit and made rounds slower, so it is now off by default. You can still switch it on in the game. The leak counts (1 and 2) are too small to rank the two setups.

Leaks and changed alibis are detected with fixed text patterns in `evaluate.py`, not by another model, and have not been reviewed by hand. One round was interrupted by a long pause, so times use the median.
<!-- results:end -->

To measure again, double-click `measure.bat` or run `python evaluate.py`. It updates this section.

## Limits

- Small local models still slip up. The results above show how often.
- The search benchmark has 20 queries written by the project's author, on one case.
- Generated cases vary in setting, people, times, motives and alibis, but share one underlying plot: a borrowed card and a swapped object.

## Files

| File | What it does |
|---|---|
| `detective.py` | Search, model connection, suspect and checker agents, game rules, terminal version |
| `cases.py` | Archive builder, case writer, solver |
| `app.py`, `static/` | Local web server and interface |
| `build_demo.py`, `docs/` | Builds and holds the online demo |
| `evaluate.py` | Search benchmark and automated interrogations |
| `test_detective.py` | Tests: `python -m unittest -v` |

Fonts: Alegreya and Alegreya Sans, under the SIL Open Font License.
