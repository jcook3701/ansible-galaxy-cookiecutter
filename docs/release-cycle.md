# Generator release preparation

The Ansible Galaxy generator's own release is separate from releases of the
projects it generates. Its source candidate is a ZIP archive of the
generator, not an installable project package.

On a clean numbered feature branch, provide the exact full commit of
a verified published baseline and the corresponding published version.
Set `RELEASE_BASELINE` and `PUBLISHED_VERSION`, then run
`make release-plan`. Run `make release-prepare` with `RELEASE_OUTPUT`
pointing to a new directory outside the checkout to export a proposed
version patch. The helper verifies all supported version fields without
applying changes, committing, tagging or publishing.

Run `make package-source` with a new `RELEASE_OUTPUT` directory to
prepare the exact committed source archive. Verify `SHA256SUMS` and
retain the complete `release.json` manifest. The main-branch Release
Preparation workflow preserves this candidate with read-only repository
permissions. No GitHub Release or package registry publication is enabled.

Legacy direct release targets at the generator root fail closed.
Generated projects retain their existing package workflows and manual
lifecycle commands. Their versions and publication approvals are separate.
