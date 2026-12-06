# Swype typing jank — initial source and Perfetto evidence (2026-12-06)

## Measurements from the user's Samsung
- Fresh active-typing gfxinfo: 753 frames, **240 missed frame deadlines (31.87%)**, 110 slow-UI-thread events, 73 high-input-latency events, p95 85ms, p99 150ms.
- Perfetto selected one `View.onTouchListener#onTouch – AlphaInputView` slice: **89.337ms elapsed**, **51.204ms Sleeping**, **36.906ms Running**, 0.768ms Runnable, ~0.459ms Runnable (Preempted).
- **Do not infer** that all touches take 89ms, that Sleeping means a lock, or that high-input-latency frame counts equal key-to-text latency. Thread-state stacks/wait reasons were not captured in these screenshots.

## Verified baseline
The read-only GitHub workflow decoded the original TEST3 APK after SHA256 verification and extracted the real `AlphaInputView` smali. It did **not** modify or sign an APK. GitHub run: https://github.com/taner-tt/Swype-Dragon-Revival/actions/runs/47638018293

## Actual code paths
- `AlphaInputView$3.touchStarted(...)`: 62 smali lines; invokes `pressKey`, `setKeyState`, `showPreviewKey`, `resetTrace`, `onTouchStarted`.
- `AlphaInputView$3.touchMoved(...)`: 95 lines; routes into `onTouchMoved`, plus preview/key-state operations.
- `AlphaInputView$3.touchEnded(...)`: **855 smali lines**, **84 invoke instructions**. Includes `XT9CoreAlphaInput.processStoredTouch` (multiple branches), `clearAllKeys`, `handleTrace`, `onTouchEnded`, `finishTrace`, `AutospaceHandler.onCharKey`, `WordRecaptureWrapper.onCharKey`, `onText`, keyboard layer/shift changes, preview hide, recapture cancellation, etc. Exact path depends on touch type/state.
- `AlphaInputView.updateSuggestions(...)`: **494 smali lines**, candidate creation/formatting and `CandidatesListView.setSuggestions`, plus multiple `Handler.sendMessageDelayed` invocations. These schedule future work; they do not prove a direct input delay.
- `AlphaInputView.handleKey(...)`: 308 smali lines, app editor/input connection and keyboard state operations.

## Findings and safeguards
1. The source provides **concrete suspects**: XT9 touch processing, completion/recapture, suggestion rendering, and preview updates.
2. There is **no demonstrated direct call to Thread.sleep/Object.wait/Future.get** in the touched callback methods in this read-only report. That does not exclude JNI, binder waits, lock contention in callees, or background scheduling.
3. No safe root-cause-specific latency patch can be justified yet from this single trace slice plus static code. In particular do **not** disable predictions, modify the core `processStoredTouch` path, bypass `onTouchEnded`, or alter long-press timeout.
4. Proposed next engineering step is **targeted low-overhead runtime tracing** around the named touch paths and XT9/suggestion calls, with explicit start/end pairs and a reversible test branch, and compare the same typing workload against the untouched version.
5. Keep original GIF, Emoji 3722, RDR Black AMOLED, long-press symbols, and swipe engine unchanged; never commit signing keys.

This report is investigative only. No claims of a fixed lag or device-tested APK.
