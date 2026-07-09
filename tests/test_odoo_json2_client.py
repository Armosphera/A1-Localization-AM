from clients.odoo_json2.odoo_json2_client import OdooJson2Client, OdooJson2Config


def test_json2_base_url_normalization():
    client = OdooJson2Client(OdooJson2Config(base_url="http://odoo.local", api_key="dummy", database="a1suite"))
    assert client.base_url == "http://odoo.local/json/2"


def test_json2_headers_redaction_not_needed_but_shape_is_correct():
    client = OdooJson2Client(OdooJson2Config(base_url="http://odoo.local/json/2", api_key="dummy", database="a1suite"))
    headers = client._headers()
    assert headers["Authorization"] == "bearer dummy"
    assert headers["X-Odoo-Database"] == "a1suite"
    assert headers["Content-Type"] == "application/json"
