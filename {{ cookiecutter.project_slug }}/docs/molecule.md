# Molecule role testing

Run `make python-install` to install the pinned Molecule tooling.

For a new role, run `make molecule-init ROLE=git` (substitute its name). Existing scenarios are preserved.

- `make molecule-contracts` runs the collection-wide read-only checks.
- `make molecule-test ROLE=git` runs an individual role's contract scenario.
  Substitute an actual role name. Existing Docker scenarios are preserved under
  their original names; the contract runner selects their separate contract scenario.
- `make molecule-runtime ROLE=git MOLECULE_ALLOW_RUNTIME=1 MOLECULE_TEST_INVENTORY=/absolute/test-inventory.yml`
  applies the actual role and verifies explicitly supplied expectations on a disposable
  SSH test machine. Run in a live collection development environment, with dependencies
  installed and any role inputs supplied in the test inventory.

Contract checks parse role YAML and check literal task includes. Missing defaults,
argument specs, or runnable entry points are reported as interface gaps, not concealed.
They do not establish successful installation, idempotence, OS compatibility or service health.

Runtime scenarios deliberately do not create or destroy machines; provision and
discard a dedicated test VM/container outside Molecule. Never reuse production
inventory. Every target must be marked disposable, use SSH and supply at least one
verification expectation. The scenario refuses empty or local target inventories.
Role-specific dependencies, network topology, secrets and OS support must be supplied
by the test fixture. Example inventory for the Git role:

```yaml
all:
  children:
    molecule_targets:
      hosts:
        git-test:
          ansible_host: "192.0.2.10"
          ansible_user: "test"
          ansible_connection: "ssh"
          molecule_disposable: true
          molecule_verify_commands:
            - ["git", "--version"]
```

Replace the documentation-only address with the isolated test machine's address.
Other roles can supply `molecule_verify_services` (systemd service names),
`molecule_verify_paths` (expected installed paths), or command argument lists.
Successful execution of these checks is not a substitute for application-specific
integration tests. Roles without a runnable entry point receive contract tests only.

The existing Molecule Docker scenarios require Docker and the Docker driver plugin.
Use a separate test Docker daemon or disposable VM for privileged scenarios.
They are never invoked by the collection-wide contract target.

Read-only contract scenarios disable Molecule prerun dependency installation.
Runtime scenarios retain dependency installation.
