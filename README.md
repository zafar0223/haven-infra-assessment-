# Haven — Platform Infrastructure Assessment

Haven is a multi-tenant real estate platform.

## Domain model

```
LandlordAccount  (the billing unit)
  └── Property
        └── Tenant
              └── ScreeningReport  (SSN, credit score)

PropertyManager  (scoped to exactly one LandlordAccount)
```

A `LandlordAccount` is the billing unit — every property, every tenant,
every report underneath it rolls up to exactly one. A `PropertyManager`
is scoped to exactly one `LandlordAccount` and everything under it.

This codebase originally tagged and checked access using whatever ID
happened to be on hand when each piece was written — that reflects how
it was built, not a spec to replicate.

The implementation uses LandlordAccount as the authorization and
billing boundary.

## Setup

Use this repository as a template, create your own repository from it,
and push your work there.

Pushing runs the checks in `.github/workflows/verify.yml`.

### Prerequisites

- Python 3.11 or newer
- Docker
- kubectl
- kind
- Git
- Linux or WSL for the MCP secure file-opening implementation

### Python environment

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m pytest
```

Windows PowerShell activation:

```powershell
.venv\Scripts\Activate.ps1
```

The MCP implementation uses Linux-specific file-opening flags.
Use Linux or WSL when executing the complete assessment.

## B0 — Kubernetes troubleshooting

The photo-api application runs on a local kind Kubernetes cluster.

The application retrieves its configuration from the haven-config
ConfigMap using its Kubernetes ServiceAccount.

### Implemented corrections

- Correct liveness probe endpoint to /healthz.
- Correct readiness probe endpoint to /ready.
- Correct Service targetPort to 8080.
- Grant the photo-api ServiceAccount least-privilege ConfigMap access.
- Restrict RBAC to the haven namespace and haven-config ConfigMap.
- Preserve all application source files under service/.

### Create the cluster and deploy

```bash
kind create cluster --name haven

docker build -t haven/photo-api:dev service/

kind load docker-image haven/photo-api:dev --name haven

kubectl apply -f k8s/

kubectl -n haven rollout status deployment/photo-api --timeout=120s

kubectl -n haven get pods

kubectl -n haven get svc

kubectl -n haven get endpoints photo-api
```

### Verify the application

Run the official verification script:

```bash
bash scripts/verify_b0.sh
```

Alternatively, expose the Service locally:

```bash
kubectl -n haven port-forward svc/photo-api 8080:80
```

From another terminal:

```bash
curl -fsS http://localhost:8080/healthz

curl -fsS http://localhost:8080/ready

curl -fsS http://localhost:8080/
```

Expected configuration values:

- region: us-east-1
- max_upload_mb: 25

The pod must be 1/1 Running and the Service must return the
configuration JSON.

### Verify least-privilege RBAC

```bash
kubectl auth can-i get configmap/haven-config \
    -n haven \
    --as=system:serviceaccount:haven:photo-api

kubectl auth can-i list configmaps \
    -n haven \
    --as=system:serviceaccount:haven:photo-api

kubectl auth can-i get secrets \
    -n haven \
    --as=system:serviceaccount:haven:photo-api
```

Expected results:

- Get haven-config: yes
- List ConfigMaps: no
- Get Secrets: no

### Troubleshooting evidence

B0.md documents the root causes, investigation methods,
corrections and actual verification results.

TERMINAL_LOG.md contains the original and corrected output of:

```bash
kubectl -n haven describe pod -l app=photo-api
```

The original pod description must be captured before applying
the corrections.

## B2 — Landlord-account authorization

Implementation:

    app/access_control.py

The authorization check resolves the ownership chain:

    ScreeningReport -> Tenant -> Property -> LandlordAccount

Access is granted only when the resolved LandlordAccount matches
the requesting PropertyManager's LandlordAccount.

### Authorization behaviour

- Allow access to reports belonging to the manager's account.
- Deny cross-account access.
- Deny missing tenant relationships.
- Deny missing property relationships.
- Deny duplicate or ambiguous relationships.
- Deny blank or invalid resolved account identifiers.
- Preserve the original function signature.
- Preserve the original models and seed data.

The implementation fails closed when ownership cannot be
resolved unambiguously.

Product-owner questions and implementation assumptions are
documented in ASK.md.

### Run authorization tests

```bash
python -m pytest tests/test_access_control.py -v
```

## B2 — Terraform cost-tagging compliance

Implementation:

    scripts/cost_tag_check.py

The checker evaluates Terraform JSON plans generically without
maintaining a hardcoded list of resource types.

### Compliance rules

1. Evaluate resources whose actions include create or update.
2. Include resource replacements.
3. Skip pure deletes, reads and no-op changes.
4. Check only resources whose after state contains a tags key.
5. Use tags_all when present; otherwise use tags.
6. Require a non-blank string landlord_account_id.
7. Report the full Terraform resource address for each violation.
8. Produce deterministic results without duplicate findings.
9. Reject malformed or unsupported plan structures.
10. Preserve valid empty-plan handling.

Tenant IDs, property IDs and other identifiers do not replace
the required landlord_account_id billing tag.

### Execute the cost checker

```bash
python scripts/cost_tag_check.py fixtures/plan.json
```

### CLI exit codes

| Exit code | Meaning |
|---|---|
| 0 | All applicable resources are compliant |
| 1 | One or more resources are missing the required billing tag |
| 2 | Invalid input, unreadable file or incorrect CLI usage |

The original fixture intentionally contains three violations.

Expected output:

```text
aws_lambda_function.mls_feed_sync: missing or blank landlord_account_id
aws_s3_bucket.listing_media: missing or blank landlord_account_id
aws_s3_bucket.scratch: missing or blank landlord_account_id
```

The expected exit code is 1.

This is the correct result for the original assessment fixture.

### Idempotency

The exact per-execution deduplication key is:

    resource["address"]

The implementation stores findings in a local set and returns
them in sorted order.

No persistent plan-level idempotency key, cache, database or
execution history is used.

Repeated execution against an unchanged plan produces identical
findings and exit codes without modifying the input.

A changed plan is evaluated again, even when its filename
remains unchanged.

### Input validation

The checker validates the supported Terraform plan envelope,
resource changes, resource addresses, supported action
combinations and applicable after states.

Terraform format versions 1.x are supported.

Minimal unversioned plans containing resource_changes are
supported for assessment and test compatibility.

A valid empty plan returns exit code 0.

Malformed documents and unsupported format versions are rejected.

Structural validation does not authenticate the origin of a
document or implement the complete Terraform JSON schema.

### Check a generated Terraform plan

For an existing Terraform configuration:

```bash
terraform plan -out=tfplan

terraform show -json tfplan > plan.json

python scripts/cost_tag_check.py plan.json
```

Terraform itself is not required to evaluate the provided
JSON fixture.

Generated plan files may contain sensitive information and
should not be committed to the repository.

### Run cost-tagging tests

```bash
python -m pytest tests/test_cost_tag.py -v

python -m pytest tests/test_cost_tag_check.py -v
```

Tests cover:

- Original fixture findings.
- Generic resource types.
- Create and update actions.
- Replacement actions.
- Non-applicable actions.
- Non-taggable resources.
- Effective-tag precedence.
- Missing and blank account identifiers.
- Invalid account identifier types.
- Malformed JSON.
- Unrelated JSON documents.
- Unsupported plan format versions.
- Invalid resource actions.
- Valid empty plans.
- Deterministic repeated execution.
- Modified temporary fixture copies.
- CLI exit codes.

The original fixtures/plan.json remains unchanged.

## B3 — MCP server

The MCP integration uses the official MCP Python SDK.

Implementation:

    mcp_server/__init__.py
    mcp_server/server.py

The server uses FastMCP and stdio transport.

Exactly one application tool is exposed:

    check_plan

The MCP server reuses find_missing_tags() from
scripts/cost_tag_check.py.

The CLI and MCP interfaces share the same plan validation
and cost-tagging logic.

### Start the server

```bash
source .venv/bin/activate

python -m mcp_server.server
```

The server communicates using MCP JSON-RPC over standard
input and standard output.

It does not expose an HTTP listener or network port.

### MCP client configuration

Example configuration for a compatible MCP client:

```json
{
  "mcpServers": {
    "haven-cost-checker": {
      "command": "/absolute/path/to/haven/.venv/bin/python",
      "args": [
        "-m",
        "mcp_server.server"
      ],
      "cwd": "/absolute/path/to/haven"
    }
  }
}
```

Replace the example paths with the actual repository location.

The client must support setting the server working directory,
or otherwise launch the server from the repository root.

### Tool input

Tool name:

    check_plan

Arguments:

```json
{
  "plan_path": "fixtures/plan.json"
}
```

The following input is also supported:

```json
{
  "plan_path": "plan.json"
}
```

### Expected tool response

```json
{
  "missing_addresses": [
    "aws_lambda_function.mls_feed_sync",
    "aws_s3_bucket.listing_media",
    "aws_s3_bucket.scratch"
  ],
  "count": 3,
  "passed": false
}
```

A non-compliant plan produces a successful tool response with
passed set to false.

Invalid input produces an MCP tool execution error.

### MCP security restrictions

The tool is restricted to JSON files directly inside fixtures/.

It rejects:

- Absolute paths.
- Parent-directory traversal.
- Nested directories.
- Non-JSON filenames.
- Invalid filename characters.
- Missing files.
- Symbolic links.
- Non-regular files.
- Files larger than 5 MiB.
- Malformed JSON.
- Invalid plan structures.

Files are opened read-only using directory-relative file
descriptors and Linux O_NOFOLLOW protection.

The implementation does not execute Terraform commands,
modify files, retrieve credentials or expose arbitrary
filesystem access.

The server validates both client-supplied filenames and
untrusted JSON document contents.

The repository and fixtures directory must remain trusted.

These application-level restrictions are not a complete
operating-system sandbox.

### Execute MCP tests

```bash
python -m pytest tests/test_mcp_server.py -v
```

Execute direct unit tests:

```bash
python -m pytest tests/test_mcp_server.py \
    -k 'not stdio_protocol' -v
```

Execute the real stdio protocol test:

```bash
python -m pytest tests/test_mcp_server.py \
    -k stdio_protocol -v -s
```

The protocol test launches the server as a subprocess using
the official MCP SDK client.

It verifies session initialization, tool discovery, structured
tool execution and invalid input rejection.

## Continuous integration

The original GitHub Actions workflow is located at:

    .github/workflows/verify.yml

The workflow executes:

- B0 Kubernetes verification using kind.
- Python 3.11 dependency installation.
- Python regression tests.

The complete pytest suite includes authorization, cost-tagging,
parser validation and MCP protocol tests.

The original workflow is preserved.

## Complete verification

Run the following commands from the repository root:

```bash
source .venv/bin/activate

python -m pip check

python -m compileall -q app scripts mcp_server tests

python -m pytest -v

python -m pytest tests/test_mcp_server.py \
    -k stdio_protocol -v -s

bash scripts/verify_b0.sh

git diff --check
```

A successful assessment requires actual successful runtime
verification, not only static inspection or expected output.

## What not to modify

The following files must remain unchanged:

- app/seed_data.py
- app/models.py
- fixtures/plan.json
- Everything under service/

The assignment's checks assume these are unchanged.

Do B0 by changing k8s/ only.

Protected-file integrity must be checked against the original
template commit, not merely the latest implementation commit.

## Where things are

| Path | Task |
|---|---|
| k8s/, service/, B0.md | B0 |
| ASK.md | Fill in before B2 |
| app/access_control.py | B2 authorization |
| scripts/cost_tag_check.py | B2 cost compliance |
| tests/test_access_control.py | Authorization tests |
| tests/test_cost_tag.py | Cost-tagging tests |
| tests/test_cost_tag_check.py | Parser regression tests |
| mcp_server/ | B3 MCP implementation |
| tests/test_mcp_server.py | MCP unit and protocol tests |
| TERMINAL_LOG.md | B0 before/after output |
| DESIGN_NOTES.md | B2 idempotency key and B3 questions |
| requirements.txt | Python dependencies |
| .github/workflows/verify.yml | Original CI workflow |

## Design decisions

DESIGN_NOTES.md documents:

- Exact idempotency key.
- Stateless and deterministic cost checking.
- Landlord-account authorization boundary.
- Fail-closed relationship resolution.
- Effective-tag precedence.
- Generic Terraform resource parsing.
- MCP transport selection.
- Restricted filesystem access.
- Untrusted input handling.
- Least-privilege Kubernetes RBAC.
- Alternative designs and implementation limitations.

## Recording

Recording link: <!-- paste your link here -->
