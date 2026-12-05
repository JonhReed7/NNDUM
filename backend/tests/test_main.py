from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from app.infrastructure.repository_checkout import with_cloned_repository
from app.schemas.analysis_schemas import AnalysisCreate
from app.schemas.project_schemas import ProjectUpdate
from app.services.oauth import _google_identity


class RepositoryCheckoutTest(TestCase):
    def test_analysis_normalizes_a_github_clone_url(self):
        payload = AnalysisCreate(repo_url="https://GitHub.com/demo/sample.git/")
        self.assertEqual(payload.repo_url, "https://github.com/demo/sample")

    def test_input_rejects_an_unsupported_repository_host(self):
        with self.assertRaises(ValidationError):
            AnalysisCreate(repo_url="https://example.com/demo/sample")

    def test_project_update_rejects_null_on_a_required_field(self):
        self.assertEqual(ProjectUpdate().model_dump(exclude_unset=True), {})
        with self.assertRaises(ValidationError):
            ProjectUpdate(repo_url=None)

    @patch("app.infrastructure.repository_checkout.Repo.clone_from")
    def test_clone_uses_the_requested_branch_without_attaching_github_credentials_to_gitlab(self, clone):
        clone.return_value.head.is_detached = False
        clone.return_value.active_branch.name = "release"
        result = with_cloned_repository(
            "https://gitlab.com/group/subgroup/sample", lambda _: "report",
            branch="release", github_token="synthetic-token",
        )
        self.assertEqual(result, ("report", "release"))
        self.assertEqual(clone.call_args.args[0], "https://gitlab.com/group/subgroup/sample.git")
        self.assertEqual(clone.call_args.kwargs["branch"], "release")
        self.assertNotIn("Authorization", repr(clone.call_args.kwargs["env"]))
        self.assertNotIn("synthetic-token", repr(clone.call_args))


class GoogleIdentityTest(TestCase):
    def test_google_identity_binds_to_the_oauth_client(self):
        local_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = datetime.now(timezone.utc)
        token = jwt.encode({
            "iss": "https://accounts.google.com", "aud": "fixture-oauth-client",
            "sub": "fixture-account", "iat": now, "exp": now + timedelta(minutes=5),
            "nonce": "fixture-nonce", "email": "verified@example.com", "email_verified": True,
        }, local_key, algorithm="RS256")

        with patch("app.services.oauth.google_keys.get_signing_key_from_jwt",
                   return_value=SimpleNamespace(key=local_key.public_key())):
            identity = _google_identity(token, "fixture-oauth-client", "fixture-nonce")
            self.assertEqual(identity.subject, "fixture-account")
            with self.assertRaises(jwt.InvalidAudienceError):
                _google_identity(token, "another-fixture-client", "fixture-nonce")
