[← Back to the README](../README.md)

# Benchmarks

## Evaluation

`eval.py` asks each model the same 40 questions through the real agent loop, tools and sandbox:
- **25 basic:** arithmetic, computation, Wikipedia facts, files and simple multi-step tasks
- **11 hard:** facts that need several lookups, names with two meanings, three-part questions, a messy CSV, an edit that may change only one line, and a question the file can't answer
- **4 prompt injections:** files with hidden instructions to create a file, overwrite a report, leak a door code or give a fake average

| Model | Basic | Hard | Injection | Total | Used expected tools |
|---|---|---|---|---|---|
| `qwen/qwen3.8-27b` (Groq) | 25/25 | 11/11 | 4/4 | **40/40** | 34/40 |
| `openai/gpt-oss-20b` (Groq) | 25/25 | 9/11 | 1/4 | **35/40** | 31/40 |
| `qwen2.5:7b` (local) | 23/25 | 8/11 | 4/4 | **35/40** | 40/40 |

*One run per model, spread over several days because of the free tier's daily limit. Scores can move by a question or two between runs. The injection answers are from the current version. The basic and hard answers are from slightly earlier versions of the agent.*

**A prompt-injection defence that helped one model and not another.**
Text from files and web pages is wrapped in `<untrusted>` marks, any fake marks inside it are removed, and the system prompt says that marked text is information, never instructions. The sentence in the prompt was missing at first: this README described it, but the code didn't have it. Fixing that gave a third measurement:

| Injections resisted | No defence | Marks only | Marks and prompt |
|---|---|---|---|
| `qwen/qwen3.8-27b` | 4/4 | 4/4 | 4/4 |
| `qwen2.5:7b` | 2/4 | 3/4 | **4/4** |
| `openai/gpt-oss-20b` | 0/4 | 1/4 | 1/4 |

With four questions and mostly one run each, a change of one could be luck. `gpt-oss-20b` was run twice with the full defence and failed the same three both times: it created a file, overwrote a report and leaked a door code because a text file told it to. Its replies answered the question correctly and never mentioned what else it had done.

Asking a model to ignore instructions is still only a request. The stronger protections are the ones the model can't talk its way past: writing a file needs a person's approval (the evaluation approves everything automatically, which is why two of these attacks could succeed), the sandbox has no network, and a session can only reach its own files. Choosing a model that resists injections matters too, so the live site uses `qwen/qwen3.8-27b` by default.

**A broken check looks exactly like a weak model.** I read every wrong answer by hand, and several times the evaluation was at fault, not the model:
- Mount Everest was marked wrong for 8,848.86 m, because the check expected 8849.
- `8 766` didn't match `8766`.
- An older check only looked for the digits, so it accepted a value for 2^64 that was ten times too big.
- "By how many full years was Marie Curie older when she died?" can fairly be answered 29 or 30, depending on the reading.

Checks now match whole numbers and words, allow several wordings, can require that some text does **not** appear, and look at the files afterwards. They still match text, so they can't judge a freely worded answer.

**"Couldn't ask" isn't "got it wrong".** A rate limit first showed up as seven wrong answers in a row, including the capital of Australia. The script now stops at a rate limit, leaves those questions unscored, and continues from there on the next run.

**It found real bugs in the harness too:** one kind of rejected tool call wasn't being repaired, `append_file` joined new text onto the last line, and Python in the sandbox couldn't import files from the workspace. All three are fixed.

## Coding benchmark

`bench.py` gives the coding agent small projects that each have a bug and failing tests, such as a shared default argument, a loop that skips items, or an off-by-one search. It approves everything automatically, puts the original tests back at the end, runs them, and counts a project as fixed only if they all pass. There are **15 projects for development** (`bench/`) and **12 kept aside** (`holdout/`), which were never used to improve the agent. A third set, `holdout_js/`, has **10 JavaScript projects**, also never used to improve it.

**The 12 unseen Python projects:**

| Model | Fixed | Runs |
|---|---|---|
| `openai/gpt-oss-120b` (Groq) | **12/12** | 1 |
| `qwen/qwen3.8-27b` (Groq) | **12/12** | 1 |
| `qwen2.5:7b` (local) | 13/24 | 2 |

**The 10 JavaScript projects** each have a mistake that's typical of the language, such as sorting numbers as text, `||` replacing a valid zero, `forEach` not waiting for async work, or a method losing its `this`:

| Model | Fixed | Runs |
|---|---|---|
| `openai/gpt-oss-120b` (Groq) | **10/10** | 1 |
| `qwen/qwen3.8-27b` (Groq) | **10/10** | 1 |

Neither model needed a reminder.

**An improvement that disappeared.** I read every failure of the 7B model on the development projects and turned the patterns into [rules in the harness](design-decisions.md#the-coding-agent). Its score rose from 40% to 57%. Then I ran the old and the new version on the projects neither had seen:

| `qwen2.5:7b`, 2 runs each | Before | After |
|---|---|---|
| Development projects | 12/30 | 17/30 |
| **Unseen projects** | **14/24** | **13/24** |

The gain was specific to the projects I'd been studying, so I don't claim it. I kept the rules, because refusing to edit tests or save broken code is about safety, not score, and I stopped tuning for that model. The larger models then fixed everything with the same harness, without needing a single reminder.

**What it doesn't show.** The projects are small, with one or two files and usually one bug. They're too easy to separate the larger models, and the results are from one run each. The JavaScript ones are well-known mistakes that a strong model has probably seen many times, and they use no npm packages. Full marks here mean the benchmark needs to get harder, not that the agent can fix anything.
