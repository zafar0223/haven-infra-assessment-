# Design Notes

## B2 — idempotency key

The exact idempotency key used to deduplicate findings is
`resource["address"]`, the full Terraform resource address.

For example:

- `aws_s3_bucket.listing_media`
- `aws_lambda_function.mls_feed_sync`
- `aws_s3_bucket.scratch`
- `aws_s3_bucket.landlord_media[0]`

The full address is used rather than the resource type, resource
name, tenant ID or landlord account ID. Terraform addresses
distinguish individual resource instances, including resources
inside modules and resources created using count or for_each.

The implementation stores violating resource addresses in a local
Python set:

    findings.add(resource["address"])

The findings are returned in sorted order:

    return sorted(findings)

This provides deterministic output and prevents duplicate findings
for the same resource address within one execution.

There is no persistent plan-level idempotency key. The checker
does not record that a plan has already been checked or suppress
findings from previous executions.

Every invocation independently reads and evaluates the current
plan contents. No database, cache, state file, timestamp or
previous execution result influences the outcome.

Idempotency is achieved through deterministic, read-only evaluation
and per-execution deduplication.

Running the checker twice against an unchanged plan produces:

- The same missing resource addresses.
- The same number of findings.
- The same ordering.
- The same CLI exit code.
- No accumulated or duplicated findings.
- No modifications to the input plan.

If a plan changes while retaining the same filename, the checker
evaluates its new contents rather than reusing a stale result.

The original fixture contains three violations:

    aws_lambda_function.mls_feed_sync
    aws_s3_bucket.listing_media
    aws_s3_bucket.scratch

The expected exit code for the original fixture is 1.

The CLI exit codes are:

- 0: All applicable resources satisfy the tagging requirement.
- 1: One or more applicable resources violate the requirement.
- 2: Invalid CLI usage, unreadable input or a handled parsing error.

The tests exercise repeated execution, deterministic output,
corrected fixture copies and effective-tag precedence.

The original fixtures/plan.json is preserved.

## B3 — MCP wrapper

### Which MCP transport did I use, and why?

I used the stdio transport provided by the official MCP Python SDK,
with FastMCP as the server implementation.

The server is started using:

    python -m mcp_server.server

The transport is explicitly configured using:

    mcp.run(transport="stdio")

Stdio was selected because this assessment requires a small,
local, read-only integration that can be launched directly by
an MCP-compatible client.

The client starts the server as a subprocess and exchanges MCP
JSON-RPC messages through standard input and standard output.

This avoids introducing:

- An HTTP listener or exposed network port.
- A separate web server deployment.
- Remote authentication infrastructure.
- TLS configuration.
- Additional network-facing attack surfaces.

The server exposes exactly one application tool:

    check_plan(plan_path: str)

The tool returns structured findings containing:

- missing_addresses: Sorted unique violating resource addresses.
- count: Number of violating resource addresses.
- passed: Whether the plan satisfies the tagging requirement.

The MCP tool calls the shared find_missing_tags() function from
scripts/cost_tag_check.py.

The cost-tagging rules are not duplicated in the MCP server.

The original CLI entry point and check_plan(plan_path: str) -> int
signature remain available.

A valid plan containing tagging violations produces a successful
MCP tool response with passed set to false. A tagging violation
is a policy finding, not a protocol failure.

Invalid input produces a tool execution error.

### What can the tool access, and how did I limit that?

The tool is intentionally restricted to JSON files located
directly inside the repository's fixtures/ directory.

The permitted directory is derived from the server's own
location rather than the client's current working directory:

    FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

Accepted input examples:

    plan.json
    fixtures/plan.json

The optional fixtures/ prefix is removed before opening the
permitted filename.

The tool rejects:

- Absolute paths.
- Parent-directory traversal.
- Nested directories.
- Non-JSON filenames.
- Empty filenames.
- Invalid filename characters.
- Missing files.
- Symbolic links.
- Non-regular files.
- Files exceeding the configured size limit.

Filename validation uses a restrictive regular expression.

The implementation opens the fixtures directory using a directory
file descriptor and opens the requested file relative to that
descriptor.

The directory is opened with:

    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

The requested file is opened with:

    os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK

The directory-relative open operation prevents the caller from
selecting arbitrary filesystem locations.

O_NOFOLLOW rejects symbolic links at the directory and requested
file components. O_NONBLOCK helps prevent blocking on special
files before their type can be validated.

The opened file is checked using os.fstat() and stat.S_ISREG()
to ensure it is a regular file.

The maximum accepted file size is:

    MAX_BYTES = 5 * 1024 * 1024

The server reads at most MAX_BYTES + 1 bytes and rejects input
that exceeds the limit.

The tool does not expose:

- Arbitrary filesystem reads.
- File creation or modification.
- Shell command execution.
- Terraform execution.
- Kubernetes administration.
- Cloud API access.
- Credential retrieval.
- Screening report access.

The original Terraform plan is opened read-only.

Only resource addresses, the finding count and the overall
policy result are returned. The complete plan contents and
unrelated tag values are not returned.

These restrictions apply to the exposed MCP tool. They are not
an operating-system sandbox for the entire Python process.

The repository and fixtures directory must remain trusted and
must not be writable by untrusted users. In particular, hard
links and manipulation of trusted ancestor directories are
outside the guarantees of the filename validation.

The secure file-opening implementation targets Linux, consistent
with the assessment environment.

### What input does the tool read that I do not control?

The MCP server receives two categories of untrusted input:

1. The plan_path argument supplied by the MCP client.
2. The Terraform JSON document contained in the selected file.

A caller may provide malformed paths, traversal attempts,
unexpected argument types or references to files that do not exist.

A Terraform plan may contain malformed JSON, unexpected data
types, missing fields, oversized content or misleading values.

The official MCP SDK provides the tool argument schema.
The server additionally validates the filename and file-access
boundary before opening the requested file.

The JSON document is parsed using json.loads().

The implementation does not evaluate input as Python code,
execute commands derived from the document or interpret plan
strings as executable instructions.

Before invoking the shared cost parser, the server validates:

- The top-level document is a dictionary.
- resource_changes exists and is a list.
- Each resource entry is a dictionary.
- Each resource address is a non-blank string.
- Each change entry is a dictionary.
- actions is a non-empty list of strings.
- Resources being created or updated have a dictionary after state.

Malformed JSON and excessive nesting encountered during JSON
decoding are handled as invalid input.

Invalid paths and filesystem errors are converted into controlled
validation errors without returning the requested file contents.

The shared cost parser additionally checks whether effective
tags are represented by a dictionary and whether the required
landlord_account_id is a non-blank string.

Missing, null, whitespace-only and non-string account values
are treated as policy violations.

The server does not verify account existence against an external
registry because no authoritative registry is provided.

Terraform resource addresses are treated as data, not instructions.
The MCP client should likewise treat returned addresses as
untrusted data rather than executable commands.

The current validation checks the plan structure needed by the
cost checker. It is not a complete Terraform JSON schema validator.

### MCP verification strategy

The unit tests cover:

- Valid original fixture execution.
- Repeated deterministic results.
- Invalid and missing filenames.
- Absolute path rejection.
- Directory traversal rejection.
- Nested path rejection.
- Invalid JSON rejection.
- Invalid plan structure rejection.
- Symbolic-link rejection.
- Maximum file size enforcement.
- Successful evaluation of a clean plan.

The stdio protocol test uses the official MCP Python SDK client
to launch the server as a subprocess.

It initializes an MCP session, discovers the available tools,
verifies that exactly one tool is exposed, invokes check_plan,
validates the structured findings and checks rejection of
invalid arguments.

The test does not replace the MCP protocol with a mock transport.

The MCP implementation must pass both the direct unit tests
and the real stdio protocol test before B3 is considered verified.

## Any other decision with a non-obvious alternative

### 1. LandlordAccount as the authorization boundary

The authorization implementation resolves the ownership chain:

    ScreeningReport -> Tenant -> Property -> LandlordAccount

The resolved landlord_account_id is compared with the requesting
PropertyManager's landlord_account_id.

The alternative was to authorize using the tenant ID, property ID
or screening report ID directly.

That approach would not represent the actual account boundary
defined in README.md and could incorrectly deny legitimate access
or permit cross-account access.

A PropertyManager is entitled to access reports belonging to
properties within their own LandlordAccount, including reports
associated with different properties under that account.

The implementation does not introduce administrator overrides,
delegated access or historical ownership rules because those
concepts are not represented by the existing domain model.

The existing models and seed data remain unchanged.

### 2. Fail-closed relationship resolution

Authorization requires exactly one matching tenant and exactly
one matching property.

Missing or ambiguous relationships result in access being denied.

Even identical duplicate records are rejected under the assumption
that ambiguous identifiers indicate inconsistent source data.

The alternative was to use the first matching record, for example
through next(), or construct a dictionary that silently overwrites
duplicate identifiers.

Those approaches could hide conflicting ownership relationships
and potentially authorize access using an incorrect account.

Failing closed is preferable because screening reports contain
sensitive personal and financial information.

The current implementation uses linear scans for simplicity.

For a larger production dataset, validated indexes or database
queries with uniqueness constraints would be more efficient.

### 3. Current ownership rather than historical ownership

The authorization decision follows the current Tenant-to-Property
and Property-to-LandlordAccount relationships.

The alternative was to preserve the landlord account that owned
the screening report when it was originally created.

Historical ownership cannot be resolved reliably using the
existing models because they do not store that history.

Current ownership is therefore used as the documented assumption
until the product owner confirms a different policy.

### 4. Generic Terraform resource parsing

The cost checker evaluates resource_changes without maintaining
a hardcoded list of AWS resource types or fixture addresses.

A resource is evaluated when its actions include create or update.

This includes replacement actions such as:

    ["delete", "create"]
    ["create", "delete"]

Pure deletes, reads and no-op changes are skipped.

A resource is considered taggable when change.after contains
a tags key, even when its value is null or an empty dictionary.

Resources without a tags key are skipped.

The alternative was to maintain a list of known taggable resource
types.

That would require continuous maintenance as providers introduce
new resources and could miss valid resources from other providers.

The generic approach follows the original assessment docstring.

### 5. Effective-tag precedence

When tags_all exists, it is used as the authoritative effective
tag collection.

Otherwise, the checker uses tags.

The alternative was to merge tags and tags_all or fall back to
tags whenever tags_all is empty or null.

That could incorrectly pass a resource whose effective tags
do not contain the required billing identifier.

Provider default_tags can appear in tags_all, so validating
only tags would also create false positives.

The presence of the tags_all key, rather than its truthiness,
determines precedence.

### 6. Strict billing-tag validation

The required landlord_account_id must be a non-blank string.

Whitespace-only values, null values and non-string values are
rejected.

The alternative was to check only whether the key exists or
whether its value is truthy.

That would allow invalid values that do not meaningfully
identify a billing account.

The checker does not accept tenant_id, property_id or other
identifiers as substitutes for landlord_account_id.

Shared infrastructure receives no automatic exemption.

No synthetic billing account or account registry is introduced
without product owner approval.

### 7. Stateless checking rather than persistent deduplication

The checker uses a local set of Terraform resource addresses
and sorts the findings before returning them.

The alternative was to store a persistent plan hash, resource
address history or previous execution result.

Persistent deduplication could suppress violations during a
subsequent CI execution and introduce unnecessary state management.

A stateless checker is simpler, deterministic and suitable for
repeated CI execution.

A content hash could be useful as a cache key in a future system,
but it is not needed for the current implementation.

### 8. Shared parser rather than duplicated logic

Both the CLI and MCP server use find_missing_tags().

The alternative was to implement separate cost-checking logic
inside the MCP server or invoke the CLI as a subprocess and
parse its human-readable output.

Duplicated logic could diverge over time.

Parsing CLI output would create an unnecessary dependency on
message formatting and subprocess behaviour.

The shared function provides structured findings directly and
keeps the cost-tagging policy in one place.

### 9. Stdio rather than Streamable HTTP

Streamable HTTP would be appropriate for a remotely accessible
MCP service or a shared deployment serving multiple clients.

However, a remote deployment would require additional controls
for authentication, authorization, TLS, request limits and
tenant isolation.

Stdio is sufficient for this local assessment and avoids
introducing a network listener.

A future remote deployment would require a separate security
and operational design.

### 10. Restricted file access rather than arbitrary plan paths

The alternative was to accept any readable JSON file on the
host filesystem.

That would allow the MCP tool to become an unintended file
disclosure mechanism.

The implementation restricts access to direct JSON files inside
fixtures/, rejects symbolic links and limits file size.

A future production implementation could accept validated plan
content directly or use an authenticated artifact store rather
than expose local filesystem paths.

### 11. Least-privilege Kubernetes RBAC

The photo-api application retrieves the haven-config ConfigMap
from the Kubernetes API.

The Kubernetes Role grants only:

- API group: core.
- Resource: configmaps.
- Resource name: haven-config.
- Verb: get.
- Namespace: haven.

The RoleBinding grants this permission to the existing
photo-api ServiceAccount.

The alternative was to grant access to all ConfigMaps, use a
ClusterRoleBinding or assign a broader administrative role.

Those alternatives would grant unnecessary permissions.

The namespaced Role and RoleBinding limit access to the
specific resource required by the application.

### 12. Separate liveness and readiness probes

The liveness probe uses /healthz.

The readiness probe uses /ready.

The alternative was to use the same endpoint for both probes.

Liveness determines whether the application process is healthy.

Readiness determines whether the application is ready to serve
requests after successfully loading its configuration.

Using the readiness endpoint as a liveness probe could cause
unnecessary container restarts during a temporary configuration
or Kubernetes API availability problem.

The Service targetPort is corrected to 8080, matching the
application's actual listening port.

The application source under service/ is not modified.

### 13. Verification using immutable source fixtures

The original fixtures/plan.json intentionally contains tagging
violations.

Changing it to make the checker return success would remove
the original assessment evidence.

The alternative is to create temporary fixture copies and
modify only those copies to demonstrate successful and
unsuccessful policy evaluation.

The tests use temporary directories and local copies to avoid
modifying protected repository files.

The original models, seed data, Terraform fixture and application
source are preserved.

### 14. Verification limitations

The cost checker and access-control implementations have
dedicated regression tests.

The MCP integration includes unit tests and a real stdio
protocol test using the official SDK.

MCP-specific execution remains unverified in the environment
where dependency installation was blocked by network and DNS
connectivity.

Successful dependency installation and execution of the complete
test suite are required before claiming full MCP verification.

Actual Kubernetes verification results belong in B0.md and
TERMINAL_LOG.md rather than being inferred from the manifests.

No successful runtime result should be claimed solely from
static inspection or expected command output.
