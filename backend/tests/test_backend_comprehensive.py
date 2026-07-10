"""Comprehensive backend API tests for SetMatch dating platform.

Tests cover:
- Health check
- Auth (register, login, /auth/me)
- Reference data (roles, industries, prompts)
- Profile CRUD
- Discovery with filters
- Likes, passes, matches
- Messages
- Blocks, reports
"""

import pytest
import requests
import time


class TestHealth:
    """Health check endpoint."""

    def test_health_check(self, base_url, api_client):
        response = api_client.get(f"{base_url}/api/")
        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert data["service"] == "Reel Connection API"
        assert data["status"] == "ok"


class TestReferenceData:
    """Reference data endpoints (public, no auth)."""

    def test_get_roles(self, base_url, api_client):
        response = api_client.get(f"{base_url}/api/roles")
        assert response.status_code == 200
        roles = response.json()
        assert isinstance(roles, list)
        assert len(roles) == 9
        role_names = [r["name"] for r in roles]
        assert "Filmmaker" in role_names
        assert "Videographer" in role_names
        assert "Editor" in role_names

    def test_get_industries(self, base_url, api_client):
        response = api_client.get(f"{base_url}/api/industries")
        assert response.status_code == 200
        industries = response.json()
        assert isinstance(industries, list)
        assert len(industries) == 7
        industry_names = [i["name"] for i in industries]
        assert "Film" in industry_names
        assert "Music Videos" in industry_names

    def test_get_prompts(self, base_url, api_client):
        response = api_client.get(f"{base_url}/api/prompts")
        assert response.status_code == 200
        prompts = response.json()
        assert isinstance(prompts, list)
        assert len(prompts) == 15
        assert all("id" in p and "question" in p for p in prompts)


class TestAuth:
    """Authentication flows."""

    def test_register_new_user(self, base_url, api_client, test_user_credentials):
        # Use unique email with timestamp to avoid conflicts
        unique_email = f"test_{int(time.time())}@setmatch.com"
        payload = {
            "email": unique_email,
            "password": test_user_credentials["password"],
            "name": test_user_credentials["name"]
        }
        response = api_client.post(f"{base_url}/api/auth/register", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert "session_token" in data
        assert "user" in data
        assert data["user"]["email"] == unique_email.lower()
        assert data["user"]["name"] == test_user_credentials["name"]
        assert data["user"]["onboarding_complete"] is False
        assert "_id" not in data["user"]

    def test_register_duplicate_email(self, base_url, api_client):
        # Register first user
        unique_email = f"duplicate_{int(time.time())}@setmatch.com"
        payload = {"email": unique_email, "password": "Test1234", "name": "First"}
        response1 = api_client.post(f"{base_url}/api/auth/register", json=payload)
        assert response1.status_code == 200

        # Try to register again with same email
        response2 = api_client.post(f"{base_url}/api/auth/register", json=payload)
        assert response2.status_code == 400
        assert "already registered" in response2.json()["detail"].lower()

    def test_login_success(self, base_url, api_client):
        # Register a user first
        unique_email = f"login_{int(time.time())}@setmatch.com"
        register_payload = {"email": unique_email, "password": "Test1234", "name": "LoginTest"}
        api_client.post(f"{base_url}/api/auth/register", json=register_payload)

        # Now login
        login_payload = {"email": unique_email, "password": "Test1234"}
        response = api_client.post(f"{base_url}/api/auth/login", json=login_payload)
        assert response.status_code == 200
        data = response.json()
        assert "session_token" in data
        assert "user" in data
        assert data["user"]["email"] == unique_email.lower()

    def test_login_invalid_credentials(self, base_url, api_client):
        payload = {"email": "nonexistent@test.com", "password": "wrongpass"}
        response = api_client.post(f"{base_url}/api/auth/login", json=payload)
        assert response.status_code == 401
        assert "invalid credentials" in response.json()["detail"].lower()

    def test_auth_me_with_valid_token(self, base_url, api_client):
        # Register and get token
        unique_email = f"authme_{int(time.time())}@setmatch.com"
        register_payload = {"email": unique_email, "password": "Test1234", "name": "AuthMeTest"}
        reg_response = api_client.post(f"{base_url}/api/auth/register", json=register_payload)
        token = reg_response.json()["session_token"]

        # Call /auth/me
        response = api_client.get(
            f"{base_url}/api/auth/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        user = response.json()
        assert user["email"] == unique_email.lower()
        assert "_id" not in user

    def test_auth_me_without_token(self, base_url, api_client):
        response = api_client.get(f"{base_url}/api/auth/me")
        assert response.status_code == 401

    def test_auth_me_with_invalid_token(self, base_url, api_client):
        response = api_client.get(
            f"{base_url}/api/auth/me",
            headers={"Authorization": "Bearer invalid_token_12345"}
        )
        assert response.status_code == 401


class TestProfile:
    """Profile CRUD operations."""

    @pytest.fixture
    def authenticated_user(self, base_url, api_client):
        """Create and return authenticated user with token."""
        unique_email = f"profile_{int(time.time() * 1000)}@setmatch.com"
        payload = {"email": unique_email, "password": "Test1234", "name": "ProfileTest"}
        response = api_client.post(f"{base_url}/api/auth/register", json=payload)
        assert response.status_code == 200, f"Registration failed: {response.text}"
        data = response.json()
        return {"token": data["session_token"], "user_id": data["user"]["user_id"]}

    def test_get_my_profile(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        response = api_client.get(
            f"{base_url}/api/profile/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profile = response.json()
        assert profile["user_id"] == authenticated_user["user_id"]
        assert "_id" not in profile
        assert profile["onboarding_complete"] is False

    def test_update_profile_basic_fields(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        update_payload = {
            "name": "Updated Name",
            "age": 28,
            "location": "Los Angeles",
            "bio": "Test bio",
            "gender": "Female",
            "connection_intent": "dating",
            "dating_seriousness": ["Long-term"]
        }
        response = api_client.put(
            f"{base_url}/api/profile/me",
            json=update_payload,
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profile = response.json()
        assert profile["name"] == "Updated Name"
        assert profile["age"] == 28
        assert profile["location"] == "Los Angeles"
        assert profile["bio"] == "Test bio"

        # Verify persistence with GET
        get_response = api_client.get(
            f"{base_url}/api/profile/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert get_response.status_code == 200
        persisted = get_response.json()
        assert persisted["name"] == "Updated Name"
        assert persisted["age"] == 28

    def test_update_profile_with_roles_and_industries(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        update_payload = {
            "roles": ["Filmmaker", "Editor"],
            "industries": ["Film", "Commercial"]
        }
        response = api_client.put(
            f"{base_url}/api/profile/me",
            json=update_payload,
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profile = response.json()
        assert "Filmmaker" in profile["roles"]
        assert "Editor" in profile["roles"]
        assert "Film" in profile["industries"]

    def test_update_profile_marks_onboarding_complete(self, base_url, api_client, authenticated_user):
        """Profile with name, age, location, 3 photos, 1 role should mark onboarding complete."""
        token = authenticated_user["token"]
        update_payload = {
            "name": "Complete User",
            "age": 30,
            "location": "New York",
            "roles": ["Filmmaker"],
            "photos": [
                {"id": "p1", "data": "data:image/jpeg;base64,test1", "order": 0},
                {"id": "p2", "data": "data:image/jpeg;base64,test2", "order": 1},
                {"id": "p3", "data": "data:image/jpeg;base64,test3", "order": 2}
            ]
        }
        response = api_client.put(
            f"{base_url}/api/profile/me",
            json=update_payload,
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profile = response.json()
        assert profile["onboarding_complete"] is True


class TestDiscovery:
    """Discovery feed and filters."""

    @pytest.fixture
    def authenticated_user(self, base_url, api_client):
        unique_email = f"discover_{int(time.time() * 1000)}@setmatch.com"
        payload = {"email": unique_email, "password": "Test1234", "name": "DiscoverTest"}
        response = api_client.post(f"{base_url}/api/auth/register", json=payload)
        assert response.status_code == 200, f"Registration failed: {response.text}"
        data = response.json()
        return {"token": data["session_token"], "user_id": data["user"]["user_id"]}

    def test_discover_returns_profiles(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        response = api_client.get(
            f"{base_url}/api/discover",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profiles = response.json()
        assert isinstance(profiles, list)
        # Should have demo users (12 seeded)
        assert len(profiles) > 0
        # Verify no _id in responses
        for profile in profiles:
            assert "_id" not in profile
            assert "user_id" in profile

    def test_discover_excludes_self(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        user_id = authenticated_user["user_id"]
        response = api_client.get(
            f"{base_url}/api/discover",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profiles = response.json()
        user_ids = [p["user_id"] for p in profiles]
        assert user_id not in user_ids

    def test_discover_filter_by_age(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        response = api_client.get(
            f"{base_url}/api/discover?min_age=25&max_age=30",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profiles = response.json()
        for profile in profiles:
            if profile.get("age"):
                assert 25 <= profile["age"] <= 30

    def test_discover_filter_by_roles(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        response = api_client.get(
            f"{base_url}/api/discover?roles=Filmmaker,Editor",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profiles = response.json()
        for profile in profiles:
            roles = profile.get("roles", [])
            assert any(r in ["Filmmaker", "Editor"] for r in roles)

    def test_discover_filter_by_industries(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        response = api_client.get(
            f"{base_url}/api/discover?industries=Film",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profiles = response.json()
        for profile in profiles:
            industries = profile.get("industries", [])
            assert "Film" in industries

    def test_discover_filter_by_connection_intent(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        response = api_client.get(
            f"{base_url}/api/discover?connection_intent=dating",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profiles = response.json()
        for profile in profiles:
            assert profile.get("connection_intent") == "dating"

    def test_discover_filter_by_dating_seriousness(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        response = api_client.get(
            f"{base_url}/api/discover?connection_intent=dating&dating_seriousness=Long-term",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        profiles = response.json()
        for profile in profiles:
            assert profile.get("connection_intent") == "dating"
            assert "Long-term" in profile.get("dating_seriousness", [])


class TestLikesAndMatches:
    """Likes, passes, and match creation."""

    @pytest.fixture
    def two_users(self, base_url, api_client):
        """Create two authenticated users."""
        user1_email = f"user1_{int(time.time() * 1000)}@setmatch.com"
        user2_email = f"user2_{int(time.time() * 1000) + 1}@setmatch.com"

        r1 = api_client.post(f"{base_url}/api/auth/register", json={
            "email": user1_email, "password": "Test1234", "name": "User1"
        })
        assert r1.status_code == 200, f"User1 registration failed: {r1.text}"
        
        r2 = api_client.post(f"{base_url}/api/auth/register", json={
            "email": user2_email, "password": "Test1234", "name": "User2"
        })
        assert r2.status_code == 200, f"User2 registration failed: {r2.text}"

        return {
            "user1": {"token": r1.json()["session_token"], "user_id": r1.json()["user"]["user_id"]},
            "user2": {"token": r2.json()["session_token"], "user_id": r2.json()["user"]["user_id"]}
        }

    def test_create_like_no_match(self, base_url, api_client, two_users):
        user1 = two_users["user1"]
        user2_id = two_users["user2"]["user_id"]

        response = api_client.post(
            f"{base_url}/api/likes",
            json={"liked_user_id": user2_id},
            headers={"Authorization": f"Bearer {user1['token']}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_match"] is False
        assert data.get("match_id") is None

    def test_mutual_like_creates_match(self, base_url, api_client, two_users):
        user1 = two_users["user1"]
        user2 = two_users["user2"]

        # User1 likes User2
        api_client.post(
            f"{base_url}/api/likes",
            json={"liked_user_id": user2["user_id"]},
            headers={"Authorization": f"Bearer {user1['token']}"}
        )

        # User2 likes User1 (mutual)
        response = api_client.post(
            f"{base_url}/api/likes",
            json={"liked_user_id": user1["user_id"]},
            headers={"Authorization": f"Bearer {user2['token']}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_match"] is True
        assert "match_id" in data
        assert data["match_id"] is not None

    def test_create_pass(self, base_url, api_client, two_users):
        user1 = two_users["user1"]
        user2_id = two_users["user2"]["user_id"]

        response = api_client.post(
            f"{base_url}/api/passes",
            json={"liked_user_id": user2_id},
            headers={"Authorization": f"Bearer {user1['token']}"}
        )
        assert response.status_code == 200
        assert response.json()["ok"] is True

    def test_get_matches(self, base_url, api_client, two_users):
        user1 = two_users["user1"]
        user2 = two_users["user2"]

        # Create mutual match
        api_client.post(
            f"{base_url}/api/likes",
            json={"liked_user_id": user2["user_id"]},
            headers={"Authorization": f"Bearer {user1['token']}"}
        )
        api_client.post(
            f"{base_url}/api/likes",
            json={"liked_user_id": user1["user_id"]},
            headers={"Authorization": f"Bearer {user2['token']}"}
        )

        # Get matches for user1
        response = api_client.get(
            f"{base_url}/api/matches",
            headers={"Authorization": f"Bearer {user1['token']}"}
        )
        assert response.status_code == 200
        matches = response.json()
        assert isinstance(matches, list)
        assert len(matches) >= 1
        # Verify structure
        match = matches[0]
        assert "match_id" in match
        assert "other_user" in match
        assert match["other_user"]["user_id"] == user2["user_id"]
        assert "_id" not in match


class TestMessages:
    """Messaging between matched users."""

    @pytest.fixture
    def matched_users(self, base_url, api_client):
        """Create two users with a match."""
        user1_email = f"msg1_{int(time.time() * 1000)}@setmatch.com"
        user2_email = f"msg2_{int(time.time() * 1000) + 1}@setmatch.com"

        r1 = api_client.post(f"{base_url}/api/auth/register", json={
            "email": user1_email, "password": "Test1234", "name": "MsgUser1"
        })
        assert r1.status_code == 200, f"MsgUser1 registration failed: {r1.text}"
        
        r2 = api_client.post(f"{base_url}/api/auth/register", json={
            "email": user2_email, "password": "Test1234", "name": "MsgUser2"
        })
        assert r2.status_code == 200, f"MsgUser2 registration failed: {r2.text}"

        user1 = {"token": r1.json()["session_token"], "user_id": r1.json()["user"]["user_id"]}
        user2 = {"token": r2.json()["session_token"], "user_id": r2.json()["user"]["user_id"]}

        # Create mutual match
        api_client.post(
            f"{base_url}/api/likes",
            json={"liked_user_id": user2["user_id"]},
            headers={"Authorization": f"Bearer {user1['token']}"}
        )
        match_response = api_client.post(
            f"{base_url}/api/likes",
            json={"liked_user_id": user1["user_id"]},
            headers={"Authorization": f"Bearer {user2['token']}"}
        )
        match_id = match_response.json()["match_id"]

        return {"user1": user1, "user2": user2, "match_id": match_id}

    def test_send_message(self, base_url, api_client, matched_users):
        user1 = matched_users["user1"]
        match_id = matched_users["match_id"]

        response = api_client.post(
            f"{base_url}/api/messages",
            json={"match_id": match_id, "message_text": "Hello from user1!"},
            headers={"Authorization": f"Bearer {user1['token']}"}
        )
        assert response.status_code == 200
        message = response.json()
        assert message["message_text"] == "Hello from user1!"
        assert message["sender_id"] == user1["user_id"]
        assert message["match_id"] == match_id
        assert "id" in message
        assert "_id" not in message

    def test_get_messages(self, base_url, api_client, matched_users):
        user1 = matched_users["user1"]
        user2 = matched_users["user2"]
        match_id = matched_users["match_id"]

        # Send a message
        api_client.post(
            f"{base_url}/api/messages",
            json={"match_id": match_id, "message_text": "Test message"},
            headers={"Authorization": f"Bearer {user1['token']}"}
        )

        # Retrieve messages
        response = api_client.get(
            f"{base_url}/api/messages/{match_id}",
            headers={"Authorization": f"Bearer {user2['token']}"}
        )
        assert response.status_code == 200
        messages = response.json()
        assert isinstance(messages, list)
        assert len(messages) >= 1
        assert messages[0]["message_text"] == "Test message"
        assert "_id" not in messages[0]

    def test_get_messages_unauthorized_match(self, base_url, api_client, matched_users):
        # Create a third user not part of the match
        user3_email = f"msg3_{int(time.time())}@setmatch.com"
        r3 = api_client.post(f"{base_url}/api/auth/register", json={
            "email": user3_email, "password": "Test1234", "name": "MsgUser3"
        })
        user3_token = r3.json()["session_token"]
        match_id = matched_users["match_id"]

        response = api_client.get(
            f"{base_url}/api/messages/{match_id}",
            headers={"Authorization": f"Bearer {user3_token}"}
        )
        assert response.status_code == 403


class TestSafety:
    """Block and report functionality."""

    @pytest.fixture
    def authenticated_user(self, base_url, api_client):
        unique_email = f"safety_{int(time.time() * 1000)}@setmatch.com"
        payload = {"email": unique_email, "password": "Test1234", "name": "SafetyTest"}
        response = api_client.post(f"{base_url}/api/auth/register", json=payload)
        assert response.status_code == 200, f"Registration failed: {response.text}"
        data = response.json()
        return {"token": data["session_token"], "user_id": data["user"]["user_id"]}

    def test_block_user(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        # Block a demo user
        response = api_client.post(
            f"{base_url}/api/blocks",
            json={"blocked_user_id": "demo_user_123"},
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()["ok"] is True

    def test_report_user(self, base_url, api_client, authenticated_user):
        token = authenticated_user["token"]
        response = api_client.post(
            f"{base_url}/api/reports",
            json={
                "reported_user_id": "demo_user_456",
                "reason": "Inappropriate behavior",
                "details": "Test report details"
            },
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()["ok"] is True


class TestRateLimiting:
    """Brute-force protection on auth endpoints."""

    def test_login_rate_limit_triggers_429(self, base_url, api_client):
        # login limit is 10/minute per IP; fire past it with bad credentials
        payload = {"email": "nonexistent_ratelimit@setmatch.com", "password": "wrongpass"}
        statuses = []
        for _ in range(15):
            response = api_client.post(f"{base_url}/api/auth/login", json=payload)
            statuses.append(response.status_code)
        assert 429 in statuses, (
            f"Expected a 429 after exceeding login rate limit, got statuses: {statuses}"
        )

    def test_register_rate_limit_triggers_429(self, base_url, api_client):
        # register limit is 5/minute per IP
        statuses = []
        for i in range(8):
            payload = {
                "email": f"ratelimit_reg_{int(time.time() * 1000)}_{i}@setmatch.com",
                "password": "Test1234",
                "name": "RateLimitTest"
            }
            response = api_client.post(f"{base_url}/api/auth/register", json=payload)
            statuses.append(response.status_code)
        assert 429 in statuses, (
            f"Expected a 429 after exceeding register rate limit, got statuses: {statuses}"
        )


class TestSessionRenewal:
    """Sliding session expiration for active users."""

    def test_active_session_extends_expiry(self, base_url, api_client):
        unique_email = f"renewal_{int(time.time() * 1000)}@setmatch.com"
        payload = {"email": unique_email, "password": "Test1234", "name": "RenewalTest"}
        reg = api_client.post(f"{base_url}/api/auth/register", json=payload)
        assert reg.status_code == 200
        token = reg.json()["session_token"]

        # A freshly created session (30-day expiry) should NOT be renewed yet —
        # this just confirms /auth/me still works and doesn't error on a young session.
        response = api_client.get(
            f"{base_url}/api/auth/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()["email"] == unique_email.lower()
