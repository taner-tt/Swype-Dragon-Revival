# Swype candidate-generation caller attribution (2026-12-06)

## Source files
- User-supplied existing `swype-touch-sampling.trace`, ART method trace v3, 43.616 seconds, main thread ART thread ID 3. **Private trace is not committed to GitHub.**
- Read-only method body artifact `swype-tap-sync-callgraph-readonly` from successful CI [47673286688](https://github.com/taner-tt/Swype-Dragon-Revival/actions/runs/47673286688), decoded from trusted TEST3 Smali.
- ART trace decoded per-thread from 14-byte records (thread ID, method ID/action, thread-CPU microseconds, wall microseconds), balancing method entry/exit. Report instances for *inner* `XT9CoreInput.common_getSuggestions`, avoiding double counting overloaded `getCandidates` wrappers. Classification uses recorded Java ancestor stack.

## Actual distribution of XT9 suggestion latency

| Runtime ancestor of inner native `common_getSuggestions` | Calls | >100 ms wall | Median wall | Mean wall | Maximum wall | Median thread CPU |
|---|---:|---:|---:|---:|---:|---:|
| `CandidatesBuilderHandler.handleMessage` | **106** | **105** | **155.11 ms** | 154.81 ms | 213.65 ms | 20.38 ms |
| `AlphaInputView.displaySuggestions` | 41 | 2 | 9.22 ms | 18.42 ms | 160.08 ms | 8.66 ms |
| `AlphaInputView$3.touchEnded` | 6 | 5 | 141.24 ms | 126.89 ms | 184.79 ms | 18.52 ms |
| **Total** | **153** | **112** | — | — | — | — |

**105/112 (93.75%)** of >100ms inner XT9 calls occur in the candidate builder handler. The other seven are five `touchEnded` and two `displaySuggestions`. These counts are from a single 43.616-second run, not a population-wide frequency or a second separate measurement.

The 106 queued-handler native calls total about **16.41 seconds of elapsed native-call duration** over the session (summing durations; *not* an independent UI-freeze metric). Median CPU time (20.38ms) is far lower than median elapsed wall time (155.11ms). This means the thread spent much of that duration without executing CPU instructions; sampled timestamps do **not** show which native lock, other thread, scheduling wait, or kernel primitive caused it.

## Static branches and why naive fixes are not justified

1. `CandidatesBuilderHandler.build(source, parameter)` removes old message **0**, then queues a new message after **15 ms**. Its `handleMessage` synchronously calls `XT9CoreInput.getCandidates(source)` *before* delivering `onBuildResult`. The real ART stack confirms these calls execute on the **main thread** via `Looper.loopOnce → Handler.dispatchMessage → CandidatesBuilderHandler.handleMessage`. Debouncing queued messages does **not** stop a native function that has already started.
2. `AlphaInputView.displaySuggestions(source,arg1,arg2)` checks for core, candidates view, input language, and `mStarted`, chooses a composing-text flag for recapture sources, then calls `getCandidates(source)` synchronously and displays the returned candidates. **39/41** such calls were under 100ms. Unconditionally removing this direct path risks breaking displayed predictions and recapture; evidence for it as dominant cause is weak.
3. `AlphaInputView.processDeferredSuggestionUpdates()` only calls `getCandidates(pendingCandidateSource)` when delayed message **9** or builder pending work exists, and cancels both queues before reading; it stores `suggestionCandidates` and clears `pendingCandidateSource`. Native ART ancestors did **not** show this method among the measured inner calls. Static existence does not imply it caused any of the observed stalls.
4. `AlphaInputView.promotingTermPunctOrSingleLetter` explicitly calls `addExplicit`, `getCandidates(TAP)`, selects the default candidate, then commits it. This is a semantic word-acceptance path, not a safe candidate for blanket skipping.
5. `AlphaInputView.updateSelection` calls `getCandidates(TAP)` only under selection-transition/composing conditions, then updates suggestion display. Not implicated as a major source in the sampled session.
6. `AlphaInputView.handleFunctionKey` on space/Enter with a pending build cancels that build and immediately reads default candidate to commit. Do **not** remove this, or autocompletion can be wrong.

## Decision
**Do not release a debounce-only or suppress-predictions APK.** Prioritize explaining the **large wall-time/CPU-time gap in `common_getSuggestions` reached via `CandidatesBuilderHandler.handleMessage`**. A background-thread fix requires proving XT9 native engine/thread safety, input-state serialization, and latest-result ordering; moving calls between threads without such evidence can race or crash XT9 and silently corrupt suggestions.

Next controlled engineering step: inspect the XT9 engine ownership, native dispatch/locking, and existing queue-worker mechanisms with read-only code review or sampled thread-state evidence. If a safe patch emerges, test space/Enter word acceptance, swipe, tap corrections, recapture, next-word predictions, long-press, Emoji 3722, RDR Black, KLIPY GIF. Keep currently working profileable signed APK.
