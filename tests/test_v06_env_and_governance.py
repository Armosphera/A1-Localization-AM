from pathlib import Path
from scripts.validate_control_pack import validate
from scripts.validate_env_profile import parse_env

ROOT = Path(__file__).resolve().parents[1]

def test_control_pack_validates():
    messages = validate(ROOT)
    assert any('acceptance gates' in msg for msg in messages)


def test_production_env_profile_safe_defaults():
    values = parse_env(ROOT / 'packaging/profiles/.env.production.example')
    assert values['A1_TLS_REQUIRED'] == 'true'
    assert values['A1_MCP_BIND_HOST'] == '127.0.0.1'
    assert values['A1_STAGING_APPLY_APPROVED'] == 'false'
    assert values['LEGACY_ERP_WRITE_TOOLS_ENABLED'] == 'false'
