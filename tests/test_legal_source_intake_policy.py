"""Owner-authorized public-source development intake policy tests."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import legal_source_intake_policy as intake


def request(**overrides):
    value = {
        "schema_version": 1,
        "source_id": "arlis_am",
        "content_class": "official_legal_act_text",
        "source_url": "https://www.arlis.am/hy/acts/82753",
        "acquisition_mode": "single_document_https",
        "intended_uses": ["local_immutable_storage", "embedding", "retrieval"],
        "bulk_crawl": False,
        "model_training": False,
        "redistribution": False,
        "contains_verbatim_source_text": True,
        "contains_personal_data": False,
        "content_scope_review_passed": False,
        "privacy_review_passed": False,
        "precedential_status_review_passed": False,
    }
    value.update(overrides)
    return value


class TestLegalSourceIntakePolicy(unittest.TestCase):
    def test_owner_authorization_unblocks_controlled_development_without_email_reply(self):
        authorization, policy = intake.load_controls()
        self.assertEqual(authorization["owner"]["name"], "Samvel Stepanyan")
        self.assertEqual(authorization["owner"]["private_owner_receipt_sha256"], intake.OWNER_RECEIPT_SHA256)
        self.assertFalse(authorization["decision"]["permission_email_response_required_before_development"])
        self.assertTrue(authorization["decision"]["controlled_public_source_development_permitted"])
        self.assertFalse(authorization["decision"]["production_release_permitted"])
        self.assertFalse(policy["runtime_integration_enabled"])
        self.assertEqual(policy["retrieval_policy_sha256"], intake._sha256_file(intake.RETRIEVAL_POLICY_PATH))

    def test_exact_arlis_official_act_is_allowed_for_local_rag_development(self):
        decision = intake.evaluate(request())
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.authority_class, "official_legislation")
        self.assertFalse(decision.permission_email_response_required_before_development)
        self.assertFalse(decision.runtime_integration_enabled)
        self.assertFalse(decision.production_release_enabled)

    def test_arlis_site_pages_host_drift_and_url_credentials_are_denied(self):
        for url in (
            "https://www.arlis.am/hy/about",
            "https://arlis.am.evil.example/hy/acts/82753",
            "https://user:secret@www.arlis.am/hy/acts/82753",
            "http://www.arlis.am/hy/acts/82753",
            "https://www.arlis.am/hy/acts/82753?view=full",
        ):
            with self.subTest(url=url), self.assertRaises(intake.IntakePolicyError):
                intake.evaluate(request(source_url=url))

    def test_src_guidance_is_local_only_and_training_or_redistribution_is_denied(self):
        value = request(
            source_id="petekamutner_am",
            content_class="official_tax_guidance",
            source_url="https://www.src.am/am/getMenusContents/25",
            content_scope_review_passed=True,
        )
        self.assertTrue(intake.evaluate(value).allowed)
        for flag in ("model_training", "redistribution", "bulk_crawl"):
            denied = copy.deepcopy(value)
            denied[flag] = True
            with self.subTest(flag=flag), self.assertRaises(intake.IntakePolicyError):
                intake.evaluate(denied)

    def test_datalex_is_metadata_only_and_requires_privacy_and_precedential_review(self):
        metadata = request(
            source_id="datalex_am",
            content_class="source_metadata",
            source_url="https://datalex.am/?case=public-example",
            acquisition_mode="single_document_metadata_https",
            intended_uses=["citation_metadata", "topic_discovery"],
            contains_verbatim_source_text=False,
            content_scope_review_passed=True,
        )
        with self.assertRaises(intake.IntakePolicyError):
            intake.evaluate(metadata)
        metadata["privacy_review_passed"] = True
        metadata["precedential_status_review_passed"] = True
        self.assertTrue(intake.evaluate(metadata).allowed)
        metadata["contains_verbatim_source_text"] = True
        with self.assertRaises(intake.IntakePolicyError):
            intake.evaluate(metadata)

    def test_accountant_article_bodies_and_embedding_are_denied(self):
        article = request(
            source_id="accountant_am",
            content_class="published_professional_article",
            source_url="https://www.accountant.am/example/",
            intended_uses=["local_immutable_storage", "embedding", "retrieval"],
            content_scope_review_passed=True,
        )
        with self.assertRaises(intake.IntakePolicyError):
            intake.evaluate(article)

    def test_accountant_metadata_remains_available_without_copying_body(self):
        metadata = request(
            source_id="accountant_am",
            content_class="source_metadata",
            source_url="https://www.accountant.am/example/",
            acquisition_mode="single_document_metadata_https",
            intended_uses=["citation_metadata", "topic_discovery"],
            contains_verbatim_source_text=False,
        )
        self.assertTrue(intake.evaluate(metadata).allowed)

    def test_accountant_comments_and_user_submissions_are_not_content_classes(self):
        for content_class in ("article_comment", "user_submission"):
            with self.subTest(content_class=content_class), self.assertRaises(intake.IntakePolicyError):
                intake.evaluate(
                    request(
                        source_id="accountant_am",
                        content_class=content_class,
                        source_url="https://www.accountant.am/example/",
                    )
                )

    def test_unknown_sources_and_content_classes_fail_closed(self):
        for value in (
            request(source_id="other_public_site"),
            request(content_class="website_presentation"),
        ):
            with self.assertRaises(intake.IntakePolicyError):
                intake.evaluate(value)

    def test_duplicate_request_keys_and_policy_escalation_are_denied(self):
        with tempfile.TemporaryDirectory() as temporary:
            duplicate = Path(temporary) / "request.json"
            duplicate.write_text('{"schema_version":1,"schema_version":1}\n', encoding="utf-8")
            with self.assertRaises(intake.IntakePolicyError):
                intake._load_json(duplicate)

            authorization = json.loads(intake.AUTHORIZATION_PATH.read_text(encoding="utf-8"))
            policy = json.loads(intake.POLICY_PATH.read_text(encoding="utf-8"))
            policy["production_release_enabled"] = True
            root = Path(temporary)
            data = root / "data" / "governance"
            data.mkdir(parents=True)
            authorization_path = data / "legal_source_development_authorization.json"
            policy_path = data / "legal_source_development_policy.json"
            retrieval_path = data / "legal_rag_source_policy_v1.json"
            authorization_path.write_text(json.dumps(authorization), encoding="utf-8")
            policy_path.write_text(json.dumps(policy), encoding="utf-8")
            retrieval_path.write_bytes(intake.RETRIEVAL_POLICY_PATH.read_bytes())
            with patch.object(intake, "ROOT", root), self.assertRaises(intake.IntakePolicyError):
                intake.load_controls(authorization_path, policy_path)

    def test_policy_host_and_content_class_escalation_are_denied(self):
        authorization = json.loads(intake.AUTHORIZATION_PATH.read_text(encoding="utf-8"))
        base_policy = json.loads(intake.POLICY_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data" / "governance"
            data.mkdir(parents=True)
            authorization_path = data / "legal_source_development_authorization.json"
            policy_path = data / "legal_source_development_policy.json"
            retrieval_path = data / "legal_rag_source_policy_v1.json"
            authorization_path.write_text(json.dumps(authorization), encoding="utf-8")
            retrieval_path.write_bytes(intake.RETRIEVAL_POLICY_PATH.read_bytes())
            for mutation in ("host", "content_class"):
                policy = copy.deepcopy(base_policy)
                accountant = policy["sources"][0]
                if mutation == "host":
                    accountant["allowed_hosts"].append("example.com")
                else:
                    accountant["content_rules"].append(
                        {
                            "content_class": "user_submission",
                            "allowed_uses": ["embedding"],
                            "verbatim_source_text_permitted": True,
                            "content_scope_review_required": False,
                            "privacy_review_required": False,
                            "precedential_status_review_required": False,
                        }
                    )
                policy_path.write_text(json.dumps(policy), encoding="utf-8")
                with (
                    self.subTest(mutation=mutation),
                    patch.object(intake, "ROOT", root),
                    self.assertRaises(intake.IntakePolicyError),
                ):
                    intake.load_controls(authorization_path, policy_path)

    def test_retrieval_policy_drift_cannot_be_rebound_into_acquisition(self):
        authorization = json.loads(intake.AUTHORIZATION_PATH.read_text(encoding="utf-8"))
        policy = json.loads(intake.POLICY_PATH.read_text(encoding="utf-8"))
        retrieval = json.loads(intake.RETRIEVAL_POLICY_PATH.read_text(encoding="utf-8"))
        retrieval["sources"][-1]["allowed_hosts"].append("example.com")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data" / "governance"
            data.mkdir(parents=True)
            authorization_path = data / "legal_source_development_authorization.json"
            policy_path = data / "legal_source_development_policy.json"
            retrieval_path = data / "legal_rag_source_policy_v1.json"
            authorization_path.write_text(json.dumps(authorization), encoding="utf-8")
            retrieval_path.write_text(json.dumps(retrieval), encoding="utf-8")
            policy["retrieval_policy_sha256"] = intake._sha256_file(retrieval_path)
            policy_path.write_text(json.dumps(policy), encoding="utf-8")
            with patch.object(intake, "ROOT", root), self.assertRaises(intake.IntakePolicyError):
                intake.load_controls(authorization_path, policy_path)


if __name__ == "__main__":
    unittest.main()
