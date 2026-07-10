# Mock Services and Contract Tests v0.7

## Conclusion

A1 integration code should be tested against mocks before touching any real system. v0.7 adds a mock Odoo JSON-2 server and contract test runner to ensure the MCP/Odoo bridge respects the approved API surface and accounting denylist.

## Mock Odoo JSON-2 server

The mock server is located at:

```text
tools/mock_odoo_json2_server.py
```

It implements minimal POST handling for `/json/2/<model>/<method>` and returns deterministic JSON for contract tests.

## Contract runner

The contract runner is located at:

```text
scripts/run_json2_contract_tests.py
```

It validates:

- contract base path;
- endpoint method definitions;
- disabled-by-default write-like endpoints;
- accounting denylist;
- mock HTTP request/response behavior.

## Usage

```bash
python3 scripts/run_json2_contract_tests.py \
  --contract data/governance/odoo_json2_contract.json \
  --mock
```

## UAT boundary

Mock tests prove interface discipline. They do not prove real Odoo business behavior. Real Odoo staging UAT still requires an isolated test database and operator approval.
