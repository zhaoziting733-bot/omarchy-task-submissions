# My dev checkout sees Go in the wrong directory

I ran an Omarchy update from a project with Go selected via mise. In the checkout, one core rebuilt, another printed a shim error, and a broken build left a partial file in front of the packaged core. Linking the checkout can leave a mix of old and new binaries.

Reproduce this with `bash /app/demo.sh`. Repair `/app/rebuild.sh` and its helper `/app/build-core.sh`. Only those two files are collected. The invocation is `bash /app/rebuild.sh MODE CHECKOUT PACKAGES BEFORE AFTER`. Paths are absolute. The last two arguments are revision IDs. The caller's directory may be unrelated.

- Process each `cmd/NAME/go.mod` once, in C filename order. A successful build replaces `bin/NAME-core` with the new executable. Other files must survive. Clean up temporary output even on failure.
- Tool selection is per module. From each module directory try `go version` once, suppressing both output streams. If Go is missing or the probe fails, treat that module as unbuildable without attempting a build. For an active toolchain, run `CGO_ENABLED=0 go build -trimpath -o OUTPUT .` there once. Keep real compiler diagnostics visible. A failed build can leave an executable fragment. A zero exit without an executable is also a failure.
- In `update` mode, handle failures independently and exit successfully. When BEFORE equals AFTER, retain a previously executable checkout core on failure. Otherwise remove stale local output so the executable of the same name in PACKAGES can take over. If that is missing or not executable, leave the slot empty for the package update. Continue with the remaining modules.
- In `link` mode ignore the revision IDs. Every failed build needs an executable in PACKAGES. Remove the corresponding local binaries only if the entire link can proceed. At the first module with neither option, report it and exit nonzero immediately with the checkout bin directory unchanged. No partially published batch, even during subsequent builds.

Print one line to standard error for each failure, using `NAME-core: kept`, `NAME-core: packaged`, `NAME-core: pending` or `NAME-core: unavailable` as appropriate. On an aborted link only the unavailable message is required. Do not modify packages, module files or the user's toolchain selection.
