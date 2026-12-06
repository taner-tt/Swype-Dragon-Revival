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
