# Local development and publication

Run `make setup` to install development tools and register the current
checkout. If tools are already installed, run `make galaxy-dev` instead.

| Command | Purpose |
| --- | --- |
| `make setup` | Install tools and register this checkout |
| `make galaxy-dev` | Link this checkout for live development |
| `make galaxy-dev-shell` | Open a shell using live collections and the virtual environment |
| `make galaxy-dev-unlink` | Remove only this checkout's link |
| `make galaxy-test-install` | Build, validate and install a local artifact |
| `make galaxy-test-shell` | Build and install an artifact and open a test shell |

The shared development directory defaults to `~/.ansible/collections-dev`.
Multiple collections can register there. Changes to linked source files are
visible immediately on the next Ansible invocation. Existing installations
and conflicting links are not overwritten. Activate live collections in
an existing Bash shell from the collection checkout:

```bash
eval "$(make -s galaxy-dev-env)"
```

Change to the orchestration checkout and run the usual playbooks. Exiting
the development shell restores the original environment. Do not enable
development paths in production. The environment helper preserves existing
ANSIBLE_COLLECTIONS_PATH entries, or uses standard installation paths if
unset. Set that variable explicitly if using custom paths in ansible.cfg.

The separate artifact test directory defaults to
`~/.ansible/collections-test`. Override GALAXY_DEV_PATH or GALAXY_TEST_PATH
on the Make command line if necessary. Install required dependencies
separately; the artifact test does not download them automatically.
The existing galaxy-build, galaxy-import and galaxy-install targets remain.

## Release preparation and automated publishing

Prepare changes on a feature branch. For a new version, update version
metadata and finalize the changelog. Run `make release` (an alias for
`make pre-release`) to prepare locally without pushing, tagging, publishing
or incrementing the version. Review and commit the generated release notes.
The separate `make git-release` target explicitly creates a GitHub release.

The hosted release candidate build installs its validation tools from
`.github/requirements/release-preparation-linux-cp311-x86_64.txt`.
This lock pins the complete dependency set and accepted wheel hashes for
CPython 3.11 on Linux x86-64. The workflow requires binary wheels and
checks dependencies after installation; unexpected package bytes fail
before the collection is built.

Refresh the lock as a reviewed parent-template change: resolve the
Ansible Core 2.19 and Galaxy Importer dependency set in a clean supported
environment, download binary wheels, review versions and hashes, audit
the resolved dependencies, and verify installation from the downloaded
wheels without an index. Rebuild and validate collection candidates before
reconciling the downstream projects. Do not copy an unrelated development
environment's entire package list. The lock does not pin the operating
system or guarantee byte-identical compressed archives.

The hosted publication and mirror jobs use separate reviewed wheel locks in
`.github/requirements/`: `release-publishing-linux-cp311-x86_64.txt` and
`release-mirror-linux-cp311-x86_64.txt`. Refresh both alongside the candidate
preparation lock, retaining common dependency versions and hashes. Verify
offline installation, dependency checks and publication-policy regression
tests before reconciling downstream projects. The mirror lock contains only
its required dependency closure. The immutable-version guard, release notes
checks, job permissions, credential handling and publication commands remain
unchanged. The local manual publishing interface is unaffected.

Manual `make galaxy-publish` defaults to the configured Ansible Galaxy
command. An operator with an existing private publishing adapter may set
`GALAXY_PUBLISH_COMMAND` in their local environment or on the Make command
line. Make activates the project Python environment before calling the adapter.
The adapter receives the exact local versioned archive as its argument;
a missing archive or failed command stops the target. Keep the adapter,
private paths and credentials outside the generated project. This override
does not change the hosted release workflow or its immutable-version guard.
Publication still requires separate authorization.

Set the repository Actions variable GALAXY_AUTO_PUBLISH to true and grant
access to the GALAXY_API_KEY secret when ready. Until enabled, publishing
is disabled, including manual dispatch. Once enabled, main pushes and
manual dispatch on main check the declared Galaxy version. Existing
versions are skipped. An unpublished version must have matching metadata,
finalized release notes and no pending YAML fragments. The workflow builds,
validates and test-installs the artifact before uploading through the
native Galaxy CLI. The Galaxy publishing job does not commit, tag or create
GitHub releases.

For public GitHub repositories, optionally set the repository Actions variable
GH_RELEASE_AUTO_PUBLISH to true alongside GALAXY_AUTO_PUBLISH.
The second release job uses the built-in GitHub token to mirror the exact
published Galaxy archive and its SHA-256 checksum to GitHub Releases. It
verifies the archive against the approved main commit before creating a
version tag and release. Existing releases and tags are never overwritten.
Temporary Galaxy metadata HTTP 404 responses are retried up to eight times
at 15-second intervals; other HTTP errors and invalid metadata fail immediately.
Retries verify existing assets or safely resume a missing GitHub release;
a source or tag mismatch stops publication. No separate package registry,
personal GitHub token or Actions artifact storage is required.

Publish jobs are serialized; finish one publication before promoting the
next version because GitHub may replace an older queued job. Retry failures
from Actions, and never reuse an already published version.

## Molecule tests

See [Molecule role testing](molecule.md) for read-only contract tests and opt-in runtime scenarios.
