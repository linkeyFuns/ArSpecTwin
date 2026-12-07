# Workspace migration: current entry

On 2026-10-08, stage132 superseded stage131's copy-with-read-only-original-bindings approach.

Code, configurations, data, saved results and new tasks now use the destination workspace.
Isolation checks passed with original-root access denied. The accepted paths no longer require
that directory. Use the [full migration guide](workspace_self_contained.en.md).

Stage131's requirement to retain the original was its actual boundary at that time, not the current
runtime requirement. The earlier guide and original bytes remain in the
[pre-import snapshot](../../migrations/20261008_full_v0.1.0/pre-import-corpus.zip). Original copy receipts
remain under `migrations/20261007_v0.1.0/`; they are not misrepresented as new migration validation.

Back up the current workspace and ZIP/Git archives before deciding to discard the original.
This task did not delete the original directory.
