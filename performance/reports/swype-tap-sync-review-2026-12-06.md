# Swype tap path: read-only synchronous-call review

Date: 2026-12-06. Baseline: SHA-256 verified original TEST3 `Swype-3722-EmojiStrip-CODE-FIX-TEST3.apk`. Existing signed GIF+80ms beta remains unchanged.

## Measurements already available
- Isolated gfxinfo active typing: 240 janky frames / 753 (31.87%), high-input-latency events 73, slow UI thread 110, p95 85ms/p99 150ms.
- One Perfetto `AlphaInputView.onTouch` slice: total 89.337ms, Sleeping 51.204ms, Running 36.906ms.
- User reports swipe faster than repeated taps; disabling suggestions or removing nine debug Log.d invokes made no perceptible change.

## Static source audit — completed
CI run: https://github.com/taner-tt/Swype-Dragon-Revival/actions/runs/47651719872
Artifact: `swype-tap-sync-callgraph-readonly` (JSON).
The script indexed 23,791 Nuance Smali methods and traversed 172 methods over three levels from `AlphaInputView$3.touchStarted`, `touchEnded`, `AlphaInputView.handleKey`, `sendKeyChar`, `updateSuggestions`.

### Findings
1. Touch down: `AlphaInputView$3.touchStarted` invokes `pressKey`, `setKeyState`, `showPreviewKey`, `resetTrace`, `onTouchStarted`. This callback is relatively small (62 Smali lines).
2. Touch up: `AlphaInputView$3.touchEnded` (855 Smali lines) has multiple branch paths into `XT9CoreAlphaInput.processStoredTouch`, `onText`, `InputContextRequestHandler`, `WordRecaptureWrapper`, `clearAllKeys`, keyboard visual state and other operations.
3. `AlphaInputView.onText` can call the `AppSpecificInputConnection` `beginBatchEdit`, `commitText`, `endBatchEdit`, and `getSelectedTextInEditor` wrappers.
4. `AlphaInputView$InputContextRequestHandler.commitText` ultimately invokes the Android `Landroid/view/inputmethod/InputConnection;->commitText` interface.
5. The call graph also reaches `InputConnection.getTextBeforeCursor`, `getExtractedText`, `setSelection`, `deleteSurroundingText`, `beginBatchEdit`, `endBatchEdit`. Those calls can require another process or the editor thread and are plausible synchronous latency sources. Their presence does **not** show which branch was executed in the measured 89ms event or which call took 51ms.
6. No direct `monitor-enter`, `Object.wait`, `Thread.sleep`, or `Thread.join` was found among the scanned 172 methods. Locks or waits in framework, native XT9, or beyond three levels are not excluded.
7. Native XT9 implementation is opaque to this Smali review. `processStoredTouch` remains another plausible time consumer.

## Inference with limits
- A potentially cross-process text-editor interaction is supported by concrete `InputConnection` call edges and is now a **priority hypothesis**, not established root cause.
- The previous 51.2ms Sleeping figure is only an aggregate thread state over one slice. It must not be assigned to Binder, the editor, XT9, or a specific lock without matching runtime evidence.
- The user has tested suggestion toggle and `Log.d` suppression; neither produced a noticeable benefit. Avoid more speculative timing/XT9 changes.
- APK and data were **not** touched by this work. Previous VerifyError when inserting trace wrappers reinforces need for a runtime smoke test before any future APK release.

## Next engineering decision
Use the *already uploaded* system trace to investigate the thread sleep's blocked reasons and Binder/IME events, or gather stack samples from a safe nonpatched build. If the editor interaction is confirmed, optimize unnecessary repeated `getTextBeforeCursor`/selection query calls with exact behavioral tests. Preserve swipe typing, suggestion behavior, long presses, GIF, Emoji 3722 and RDR black.

## UPDATE — Direct inspection of the user's original Perfetto protobuf (same day)

**This supersedes the earlier hypothesis that a slow response from an editor-side InputConnection Binder call is the leading explanation.**

Used original uploaded 125,463,347-byte `.perfetto-trace`, directly decoded Android ftrace `print` begin/end messages for main thread TID 24170 and `binder_transaction` message timestamps. The Perfetto trace processor CLI was unavailable, so this is a targeted protobuf inspection, not a full Perfetto SQL/scheduler analysis.

736 complete `View.onTouchListener#onTouch – AlphaInputView` slices:
- median **1.535ms**, p75 **2.130ms**, p90 **3.693ms**, p95 **4.819ms**, p99 **6.908ms** (nearest-rank-ish sorted index definition for p99).
- **6/736 (0.82%)** took >50ms: **89.337**, **127.939**, **151.133**, **153.668**, **182.436**, **243.908ms**.
- Every one of these six was an **`ACTION_UP`** finger-release event, verified against the immediately preceding matching `dispatchInputEvent MotionEvent UP` trace label.
- The other 730 were <=7.646ms (largest remaining).
- A corresponding `binder_transaction` to process 18250 with **code 10, flags 17 (oneway bit set)** appears **at the *end*** of five of six outliers, at offsets 89.074/89.337, 127.791/127.939, 150.694/151.133, 153.549/153.668 and 182.309/182.436ms respectively. This is **consistent with an input/editor operation following a long period inside Swype before sending**, NOT proof of a wait for a slow reply from the editor. The sixth outlier (243.908ms) has other binder calls to 18250 at 242.946 and 243.267ms.
- A synchronous binder call with flags 16 during the 89ms case, at offset 11.062ms, was followed by an incoming Binder reply at approximately 11.178ms; this particular call cannot alone account for the remainder of the 89ms interval.
- The ftrace packet stream as inspected had *no ordinary ftrace `sched_switch` event (field 4)*. Although the user's Perfetto screenshot displays 51.2ms of Sleeping for one example, our restricted decoder **cannot identify the sleep syscall, exact blocking stack, owner thread or native XT9 function**. No assertion about a lock, text editor wait, vsync, or scheduler root cause is justified.

**Revised priority**: investigate the `ACTION_UP` release path and why a small subset of releases block before final editor send. Native XT9 / terminal touch state remain candidates, but are **not proven causes**. Do not patch `InputConnection` or change XT9 based solely on this analysis.

**Safety**: No APK changes, no signing, no loggers or instrumentation added.

### Breakdown by finger event type (736 total)

| Event | Count | Median duration | Maximum | Over 50ms |
|---|---:|---:|---:|---:|
| `ACTION_DOWN` | 138 | 1.852ms | 6.444ms | 0 |
| `ACTION_MOVE` | 456 | 1.127ms | 3.693ms | 0 |
| `ACTION_UP` | 138 | 2.492ms | 243.908ms | **6 (4.35%)** |
| Pointer-down / pointer-up | 4 | ~2ms | 2.797ms | 0 |

**All extreme 89-244ms stalls are concentrated in 6 of the 138 ACTION_UPs; none in 138 downs or 456 moves.**

## Focused follow-up: exact branches visible in tap-release method

Re-read the previously produced callgraph JSON for the concrete `AlphaInputView$3.touchEnded` body (855 Smali lines). It has **three distinct static callsites** for `XT9CoreAlphaInput.processStoredTouch(I[C)Z`, **two** for `AlphaInputView.onText(CharSequence,J)`, and paths through `WordRecaptureWrapper.onCharKey`, `AutospaceHandler.onCharKey`, `setKeyState`, `hideKeyPreview`, `clearAllKeys`, `updateShiftKeyState`, and `InputContextRequestHandler.commitText`. They are **alternative branches**, not a claim that each executes three times for one tap.

A single generic `onTouch` timing record cannot locate which of those branches consumed the 51ms Sleeping. The known long `ACTION_UP` outliers and the terminal Binder send favor investigating **pre-commit release handling**, while a time-consuming native XT9 call remains an **unproven** possibility. No direct patch to XT9 or `InputConnection` follows from this evidence. Production APK unchanged.

## Subsequent diagnostic decision (2026-12-06, no app code changes)

The already captured 736 onTouch slices can separate **ACTION_DOWN/MOVE/UP**, but lack unique in-method instrumentation or sampled Java call stacks for each `touchEnded` branch. The trace **cannot** truthfully identify which of three `processStoredTouch` callsites, or whether `WordRecaptureWrapper` vs `AutospaceHandler`, ran in those six slow events.

Next safe test is **non-APK Android `am profile start --sampling 1000`** with the existing installed version, conditional on device supporting profiling of this app. An associated Windows PowerShell collection script has been produced for the user. It never writes Smali or changes APK/app data. If Android refuses permission/non-profileable app, preserve the current working keyboard and report the limitation. Profiling is sampled and does not guarantee capturing all rare stalls. 

## ART sampled method trace update — confirmed candidate-generation hotspot

The user installed the safe profileable test APK and supplied `swype-touch-sampling.trace` (ART trace version 3, 43.616 sec, PID 19250). Binary method trace decoded using 14-byte records and a per-thread event-stack; no app patch. This is **a different measurement session** from the older Perfetto ftrace.

Main thread (ART thread id 3) **observed method instances**, with estimated sample-boundary elapsed times:

| Method | Instances | >=100 ms | Median elapsed |
|---|---:|---:|---:|
| `XT9CoreInput.getCandidates` / `common_getSuggestions` | 153 | **112** | **145.49 ms** |
| `AlphaInputView$3.touchEnded` | 137 | **5** | 1.25 ms |
| `XT9CoreInput.processStoredTouch` / `common_processStoredTouch` | 129 | **0** | 1.22 ms |
| `AppSpecificInputConnection.reSyncFromEditor` | 17 | 0 | 12.64 ms |

**All five >100ms sampled `touchEnded` instances enclose slow `XT9CoreInput.getCandidates → common_getSuggestions`**:
- `touchEnded` 186.333ms wall /27.357ms thread CPU, nested `getCandidates` 184.794ms wall/25.847ms CPU
- 156.486/22.022, nested 154.15/19.72ms
- 145.799/12.529, nested 144.29/11.09ms
- 140.654/19.593, nested 138.19/17.32ms
- 136.968/23.241, nested 135.81/22.09ms

Crucially many of the 112 slow `getCandidates` invocations happen **outside** `touchEnded`, triggered by `handleMessage` on Swype's main thread (up to 214.59ms wall). Such asynchronous-by-message-but-main-thread work can delay subsequent taps. `processStoredTouch` itself was comparatively fast (max observed 4.636ms) and is no longer the leading hotspot.

**Scope**: ART sampling yields approximate boundaries and cannot prove which native XT9 internal condition stalls (low CPU vs wall time suggests waiting/scheduling). Disabling displayed suggestions in user settings did not perceptibly help, but may not disable native getCandidates. Do **not** disable predictions, remove `getCandidates`, or alter touch smali without first tracing all message-based candidate-update callers and preserving swipe/autocorrection. Prior VerifyError makes unchecked instrumentation unsafe. Existing working APK remains intact.

### Correlated static callsites

Previous read-only `alpha-input-touch.json` audit confirms **two independently important** candidate generation routes:
1. `AlphaInputView.handleFunctionKey` (invoked from `touchEnded` release path) directly calls `XT9CoreAlphaInput.getCandidates()`. It also checks `CandidatesBuilderHandler.hasPendingBuild()` and `removePendingBuild()`. Do not assume safe elimination of call: it may supply default candidate for space, enter or committed word.
2. `AlphaInputView$1.handleMessage` calls `AlphaInputView.updateSuggestions(Candidates.Source)` and other handlers. ART captured many `handleMessage -> getCandidates -> common_getSuggestions` stacks. Message code and actual candidate lifetime need to be identified before any coalescing/debounce. Neither UI suggestion toggle nor vibration disabled this path in subjective testing.

**Engineering priority**: map `CandidatesBuilderHandler` message scheduling, check whether multiple queued updates can be safely coalesced *without dropping latest state*, and review XT9 mutex/native boundary. No APK modifications from this audit.
