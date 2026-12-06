# Swype candidate scheduling — verified read-only audit (2026-12-06)

## Scope and input
Read only the APKTool-decoded *verified original TEST3* Swype Smali, via GitHub workflow run 47672562374. Static review indexes **23,791 methods** across **2,884 classes**, selects **19 exact methods** and **84 referencing callsite methods**. The previously uploaded ART profile (43.616 seconds) recorded 153 `XT9CoreInput.getCandidates` instances, 112 lasting at least 100 ms; five long `touchEnded` samples encompassed `getCandidates`. Static callsites do not establish which path ran for each sample.

## What was actually found

**1. CandidatesBuilderHandler already debounces.** In
`com/nuance/swype/input/keyboard/CandidatesBuilderHandler.smali`:

- `build(source, parameter)` unconditionally calls `removeMessages(0)`.
- Creates one message `what=0` with `BuildParameter(source, parameter)`.
- Calls `sendMessageDelayed(..., 0x0f)`: **15 ms**.
- `hasPendingBuild()` is exactly `hasMessages(0)`; `removePendingBuild()` is exactly `removeMessages(0)`.
- `handleMessage` calls `XT9CoreInput.getCandidates(source)` and passes result to `onBuildResult` on the handler's executing thread. **The handler is delayed, not a worker-thread computation.** `removeMessages` does **not** preempt `getCandidates` once executing.

**2. AlphaInputView also already cancels/reschedules delayed work.** In
`AlphaInputView.updateSuggestions(source, noComposingText)`:

- `TAP` checks/removes pending message **`what=9`** and reschedules an updated message after `0x46` = **70 ms**.
- `NEXT_WORD_PREDICTION`, `RECAPTURE`, `RECAPTURE_BY_TEXT_SELECTION`, and the default case also remove/repost `what=9` at 70 ms.
- `CAPS_EDIT` may remove/repost **`what=13`** at 70 ms when another update is pending.
- `AlphaInputView$1.handleMessage` dispatches **`what=9`** to an internal candidate display handler and **`what=13`** to `updateSuggestions(CAPS_EDIT)`.
- Therefore an unconditional extra “remove duplicate queued messages” patch would repeat existing logic and is not justified.

**3. Direct native suggestion generation bypasses queue coalescing for correctness.**
In `AlphaInputView.handleFunctionKey`, on a **space (0x20) or Enter (0x0a)**, when a candidate build is pending, code explicitly calls `removePendingBuild()` and then synchronous `mAlphaInput.getCandidates()` to retrieve the default candidate and commit it before finishing the key. Skipping or merely delaying this call risks changing word acceptance and autocorrection. Other synchronous direct `getCandidates` callsites are present in `displaySuggestions`, `processDeferredSuggestionUpdates`, `promotingTermPunctOrSingleLetter`, and `updateSelection`. Their exact runtime frequency has **not** been established.

**4. XT9 native boundary.** `XT9CoreInput.getCandidates(source, max, recaptureInfo)` calls `common_getSuggestions(inputContext, max, recapturedFieldInfo)` and then wraps the result as candidates. ART indicates this call can take ~100–200 ms wall with much less CPU time, but neither this static audit nor sample timestamps proves precisely which native lock, thread or operation causes waiting.

## Engineering decision

**No debounce-only APK and no disabling of candidate generation.** The 15 ms and 70 ms queues already coalesce queued updates, and the costly call can occur *after* a queued message has begun executing. Such a running native call may stall the IME main thread, which cannot be fixed by calling `removeMessages()` again.

Prioritize future inspection of the precise `displaySuggestions` and `processDeferredSuggestionUpdates` branches, and runtime stacks/wait reasons *inside* `common_getSuggestions`. A patch should require evidence of a safe stale-result discard or a specific redundant synchronous call, with explicit tests for space/Enter default-candidate acceptance, swipe composition, autocorrect, recapture, next-word predictions, long-press, Emoji 3722, RDR Black and KLIPY GIF.

**Safety**: No bytecode, APK, manifest, app data or signing changes in this audit. Previous `VerifyError` on touch-method instrumentation remains a release blocker for ad hoc bytecode probes.
