# Checking the Linux runtime

The [Linux job](https://github.com/BenLewies/Accent/actions/runs/45534446182/job/138937483444)
succeeded at commit `a98a807b189be8def6a7f3bc3b22867e77509e36`.
The macOS job was cancelled. The CI artifact has expired, so the following
checks establish consistency with the recorded build inputs and hashes.
They do not independently attest to the compiler output.

From a full Git checkout at the proposed revision, run

```sh
set -e
python3 scripts/bundle_runtime.py --check
git diff --exit-code a98a807b189be8def6a7f3bc3b22867e77509e36 HEAD -- \
  Cargo.toml Cargo.lock src assets vendor dist/linux/gnome-extension scripts/bundle_runtime.py
git diff --exit-code c18e1b0bf178d0474be1468d837039982daa7917 HEAD -- dist/omarchy/runtime
sha256sum dist/omarchy/runtime/linux-x86_64/accent
```

Both diffs should be empty. Compare the last line to the binary SHA-256 in
[BUILD.json](../dist/omarchy/runtime/linux-x86_64/BUILD.json).
To build from source, use `cargo build --release --locked` as in the
[workflow](../.github/workflows/ci.yml). Compiler and host differences can change the output.

Commit `9df1d2b` added a README screenshot under `assets/`, which is included
in the runtime digest. Keep documentation images in `docs/` to avoid changing
the recorded inputs. Changes to runtime assets still require a new bundle.
