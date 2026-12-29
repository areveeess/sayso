[← Back to the README](../README.md)

# Limitations

These are things I've observed and haven't solved yet:

- **Models still hallucinate, and bigger ones do it more convincingly.** Even with grounding, `qwen2.5:7b` sometimes mixes its own (possibly wrong) knowledge into answers, especially on multi-hop questions that need several facts connected together. Example: with the correct Wikipedia entry in front of it, the model named Johnny Joestar's Stand correctly (Tusk, all four Acts), but in the same answer called him "the son of Jonathan Joestar". That claim isn't in the source, and it's wrong. On Groq, `qwen/qwen3.8-27b` was told Gyro Zeppeli's page summary, which doesn't name his Stand. Instead of saying so, it answered "The Grateful Dead" (a different character's Stand from another part of the series) and listed invented techniques underneath, neatly formatted.
- **Models can skip tools entirely.** The grounding rule only applies when a tool is used, so `gpt-oss-20b` answered "where is Ranchi?" from memory. Requiring a search for every factual question would need a stricter prompt.
- **Models still invent page titles.** Asked about the Acts of Tusk, the local model searched for `Tusk (JoJo's Bizarre Adventure)`, which doesn't exist, before using the answer it already had.
- **Ambiguous names land on disambiguation pages.** A topic like "Mercury" is a real page, but it's a list of meanings, so the model has to fetch a specific title from it.
- **Rate limits can still win.** A question can take several model calls, so free-tier rate limits are reached quickly. The client retries a `429` twice with a short backoff, but if the limit lasts longer than that, the user gets the error as a reply and has to ask again.
- **Keyword focus is naive.** When there's no redirect section to use, `focus` takes the first match, so a generic word like "stand" can land on "to stand out" instead of the relevant section. When that happens, the model can misread the wrong section (for example, giving one character's ability to another).
- **Partial answers.** For a two-part question, the model sometimes answers only one part, even when the source covers both.
- **A timeout or crash wipes all variables.** Stopping stuck code means restarting the kernel, so everything in memory is lost. The model is told, and files are kept, but long setups have to be re-run.
- **Lots of approvals.** Every code run asks for approval, which is safe but adds up over a long session.
- **The model sometimes refuses test code.** It wouldn't run a deliberately huge allocation to test the memory limit, so harness failure paths are tested by calling the tools directly instead.
- **Quotes in the question can break tool calls.** Asking to count the vowels in `"supercalifragilistic"` (with quotes) made the model produce a tool call that couldn't be read, so the reply was empty. The same question without quotes worked. The harness now shows a warning instead of printing nothing.
- **Approval fatigue.** A permission prompt only helps if the user actually reads it. It's easy to press `y` on a bad write.
- **The coding agent fixes Python and plain JavaScript**, and has only been measured on small projects. It needs at least one test: pytest for Python, or Node's built-in `node:test` for JavaScript. The sandbox has no internet, so projects that need npm packages (React, Jest, TypeScript) won't run. Edits that would break Python syntax are refused before saving, but a broken JavaScript edit only shows up when the tests run.
- **Wrong tool choice.** The model sometimes uses `write_file` when `append_file` was the right tool.
- **The live server is for one trusted person, not the public.**
  - there's one shared key, not per-user accounts
  - approval shows the person what will run, but anyone with the key can approve it
  - there's no limit on failed key attempts or on messages per minute
  - it's a single small server, so if it goes down, so does the site
- **An approval exactly at the timeout can be misreported.** If a yes arrives in the same instant its request times out, the endpoint can still reply `{"approved": true}` although the tool didn't run. It can't approve anything else, and the message reply's `tool_calls` shows what really happened.
- **Expiry is lazy.** An idle session is only removed when someone creates a new session. Until then, its container keeps using memory, and it still answers messages.
- **Sessions live in memory.** Restarting the server forgets every conversation (the cleanup removes their containers and files).
- **The reply arrives in one piece.** A message can take 10 seconds or more. The steps can be followed through `/pending`, but the text of the answer isn't streamed.
- **Session files are temporary.** Ending a web session, letting it expire or restarting the server deletes its workspace, so download anything you want to keep first.
