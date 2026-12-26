# Written by clients/generate.mjs from docs/api/openapi.json.
from typing import Any

_UNSET: Any = object()


class Calls:
    def _call(self, method, path, query=None, body=None) -> Any:
        raise NotImplementedError

    def list_buckets(self) -> dict:
        """List buckets."""
        return self._call("GET", ("/buckets",))

    def create_bucket(self, *, name: str, versioning: bool = _UNSET, object_lock: bool = _UNSET, encryption: bool = _UNSET) -> Any:
        """Create a bucket."""
        return self._call("POST", ("/buckets",), body={"name": name, "versioning": versioning, "object_lock": object_lock, "encryption": encryption})

    def get_bucket(self, bucket: str) -> Any:
        """Details of a bucket."""
        return self._call("GET", ("/buckets/{bucket}", bucket,))

    def delete_bucket(self, bucket: str) -> Any:
        """Delete an empty bucket."""
        return self._call("DELETE", ("/buckets/{bucket}", bucket,))

    def get_bucket_policy(self, bucket: str) -> dict:
        """Read the bucket policy."""
        return self._call("GET", ("/buckets/{bucket}/policy", bucket,))

    def set_bucket_policy(self, bucket: str, *, document: str) -> Any:
        """Replace the bucket policy."""
        return self._call("PUT", ("/buckets/{bucket}/policy", bucket,), body={"document": document})

    def delete_bucket_policy(self, bucket: str) -> Any:
        """Remove the bucket policy."""
        return self._call("DELETE", ("/buckets/{bucket}/policy", bucket,))

    def set_bucket_versioning(self, bucket: str, *, enabled: bool) -> Any:
        """Turn versioning on or suspend it."""
        return self._call("PUT", ("/buckets/{bucket}/versioning", bucket,), body={"enabled": enabled})

    def set_bucket_encryption(self, bucket: str, *, enabled: bool) -> Any:
        """Encrypt new objects on disk."""
        return self._call("PUT", ("/buckets/{bucket}/encryption", bucket,), body={"enabled": enabled})

    def set_bucket_object_lock(self, bucket: str, *, default: Any) -> Any:
        """Turn object lock on, or change the default retention."""
        return self._call("PUT", ("/buckets/{bucket}/object-lock", bucket,), body={"default": default})

    def get_bucket_lifecycle(self, bucket: str) -> dict:
        """Read the lifecycle rules."""
        return self._call("GET", ("/buckets/{bucket}/lifecycle", bucket,))

    def set_bucket_lifecycle(self, bucket: str, *, rules: list) -> Any:
        """Replace the lifecycle rules; an empty list removes them."""
        return self._call("PUT", ("/buckets/{bucket}/lifecycle", bucket,), body={"rules": rules})

    def set_bucket_tags(self, bucket: str, *, tags: dict) -> Any:
        """Replace the tags of a bucket."""
        return self._call("PUT", ("/buckets/{bucket}/tags", bucket,), body={"tags": tags})

    def set_bucket_cors(self, bucket: str, *, rules: list) -> Any:
        """Replace the rules for web pages of other origins; an empty list removes them."""
        return self._call("PUT", ("/buckets/{bucket}/cors", bucket,), body={"rules": rules})

    def get_bucket_notifications(self, bucket: str) -> dict:
        """Read the notification rules and what waits to be sent."""
        return self._call("GET", ("/buckets/{bucket}/notifications", bucket,))

    def set_bucket_notifications(self, bucket: str, *, rules: list) -> Any:
        """Replace the notification rules; the field queue is ignored."""
        return self._call("PUT", ("/buckets/{bucket}/notifications", bucket,), body={"rules": rules})

    def get_bucket_replication(self, bucket: str) -> dict:
        """Read the replication rules and what waits to be sent."""
        return self._call("GET", ("/buckets/{bucket}/replication", bucket,))

    def set_bucket_replication(self, bucket: str, *, rules: list) -> Any:
        """Replace the replication rules; the field queue is ignored."""
        return self._call("PUT", ("/buckets/{bucket}/replication", bucket,), body={"rules": rules})

    def sync_bucket_replication(self, bucket: str, *, id_: str) -> Any:
        """Copy all objects again that the other side does not have."""
        return self._call("POST", ("/buckets/{bucket}/replication/sync", bucket,), body={"id": id_})

    def list_targets(self) -> dict:
        """List web hooks and S3 servers."""
        return self._call("GET", ("/admin/targets",))

    def create_target(self, *, name: str, kind: str, url: str, region: str = _UNSET, access_key: str = _UNSET, secret: str = _UNSET, ca: str = _UNSET) -> Any:
        """Add a web hook or an S3 server."""
        return self._call("POST", ("/admin/targets",), body={"name": name, "kind": kind, "url": url, "region": region, "access_key": access_key, "secret": secret, "ca": ca})

    def update_target(self, target: str, *, kind: str, url: str, region: str = _UNSET, access_key: str = _UNSET, secret: str = _UNSET, ca: str = _UNSET) -> Any:
        """Change a target."""
        return self._call("PUT", ("/admin/targets/{name}", target,), body={"kind": kind, "url": url, "region": region, "access_key": access_key, "secret": secret, "ca": ca})

    def delete_target(self, target: str) -> Any:
        """Remove a target that no bucket uses."""
        return self._call("DELETE", ("/admin/targets/{name}", target,))

    def test_target(self, target: str) -> dict:
        """Try to reach a target with its credentials."""
        return self._call("POST", ("/admin/targets/{name}/test", target,))

    def set_object_tags(self, bucket: str, *, key: str, tags: dict) -> Any:
        """Replace the tags of an object."""
        return self._call("PUT", ("/buckets/{bucket}/object/tags", bucket,), query={"key": key}, body={"tags": tags})

    def list_object_versions(self, bucket: str, *, key: str) -> dict:
        """Versions of one object, newest first."""
        return self._call("GET", ("/buckets/{bucket}/versions", bucket,), query={"key": key})

    def change_object_version(self, bucket: str, *, key: str, id_: str, action: str) -> Any:
        """Make a version the current one, or delete it for good."""
        return self._call("POST", ("/buckets/{bucket}/versions", bucket,), body={"key": key, "id": id_, "action": action})

    def list_deleted_objects(self, bucket: str, *, prefix: str = _UNSET, after: str = _UNSET) -> dict:
        """Objects hidden by a delete marker."""
        return self._call("GET", ("/buckets/{bucket}/deleted", bucket,), query={"prefix": prefix, "after": after})

    def restore_deleted_object(self, bucket: str, *, key: str, id_: str) -> Any:
        """Bring a deleted object back."""
        return self._call("POST", ("/buckets/{bucket}/undelete", bucket,), body={"key": key, "id": id_})

    def get_sharing(self, bucket: str, *, key: str = _UNSET) -> dict:
        """What people without an account can read."""
        return self._call("GET", ("/buckets/{bucket}/sharing", bucket,), query={"key": key})

    def set_public_access(self, bucket: str, *, path: str, public: bool) -> dict:
        """Make an object, a folder or the bucket public or private."""
        return self._call("PUT", ("/buckets/{bucket}/sharing/public", bucket,), body={"path": path, "public": public})

    def create_share_link(self, bucket: str, *, key: str, seconds: int, download: bool) -> dict:
        """Create a link to an object."""
        return self._call("POST", ("/buckets/{bucket}/sharing/links", bucket,), body={"key": key, "seconds": seconds, "download": download})

    def delete_share_link(self, bucket: str, *, id_: str) -> Any:
        """End a link."""
        return self._call("DELETE", ("/buckets/{bucket}/sharing/links", bucket,), query={"id": id_})

    def delete_objects(self, bucket: str, *, keys: list = _UNSET, prefix: str = _UNSET) -> dict:
        """Delete up to 1000 keys, or a folder: repeat it while more is true."""
        return self._call("POST", ("/buckets/{bucket}/delete", bucket,), body={"keys": keys, "prefix": prefix})

    def list_unfinished_uploads(self, bucket: str) -> Any:
        """Unfinished multipart uploads."""
        return self._call("GET", ("/buckets/{bucket}/uploads", bucket,))

    def abort_upload(self, bucket: str, *, key: str, id_: str) -> Any:
        """Abort a multipart upload."""
        return self._call("DELETE", ("/buckets/{bucket}/uploads", bucket,), query={"key": key, "id": id_})

    def list_users(self) -> dict:
        """List users."""
        return self._call("GET", ("/iam/users",))

    def create_user(self, *, name: str, password: str = _UNSET, policies: list = _UNSET, groups: list = _UNSET) -> Any:
        """Create a user."""
        return self._call("POST", ("/iam/users",), body={"name": name, "password": password, "policies": policies, "groups": groups})

    def get_user(self, user: str) -> dict:
        """Details of a user."""
        return self._call("GET", ("/iam/users/{name}", user,))

    def delete_user(self, user: str) -> Any:
        """Delete a user."""
        return self._call("DELETE", ("/iam/users/{name}", user,))

    def set_user_status(self, user: str, *, status: str) -> Any:
        """Enable or disable a user."""
        return self._call("POST", ("/iam/users/{name}/status", user,), body={"status": status})

    def set_user_password(self, user: str, *, password: str) -> Any:
        """Set a user's password."""
        return self._call("POST", ("/iam/users/{name}/password", user,), body={"password": password})

    def reset_user_mfa(self, user: str) -> Any:
        """Remove a user's second factor."""
        return self._call("POST", ("/iam/users/{name}/mfa/reset", user,))

    def attach_user_policy(self, user: str, *, policy: str) -> Any:
        """Attach a policy."""
        return self._call("POST", ("/iam/users/{name}/policies", user,), body={"policy": policy})

    def detach_user_policy(self, user: str, policy: str) -> Any:
        """Detach a policy."""
        return self._call("DELETE", ("/iam/users/{name}/policies/{policy}", user, policy,))

    def list_user_sessions(self, user: str) -> Any:
        """Open sessions of a user."""
        return self._call("GET", ("/iam/users/{name}/sessions", user,))

    def delete_session(self, session_id: str) -> Any:
        """End a session."""
        return self._call("DELETE", ("/iam/sessions/{id}", session_id,))

    def list_user_access_keys(self, user: str) -> dict:
        """List a user's access keys."""
        return self._call("GET", ("/iam/users/{name}/keys", user,))

    def create_access_key(self, user: str, *, description: str = _UNSET, expires_in_days: int = _UNSET, policy: str = _UNSET) -> dict:
        """Create an access key or service account."""
        return self._call("POST", ("/iam/users/{name}/keys", user,), body={"description": description, "expires_in_days": expires_in_days, "policy": policy})

    def set_access_key_status(self, key_id: str, *, status: str) -> Any:
        """Enable or disable a key."""
        return self._call("POST", ("/iam/keys/{id}/status", key_id,), body={"status": status})

    def delete_access_key(self, key_id: str) -> Any:
        """Delete a key."""
        return self._call("DELETE", ("/iam/keys/{id}", key_id,))

    def list_groups(self) -> dict:
        """List groups."""
        return self._call("GET", ("/iam/groups",))

    def create_group(self, *, name: str) -> Any:
        """Create a group."""
        return self._call("POST", ("/iam/groups",), body={"name": name})

    def get_group(self, group: str) -> dict:
        """Details of a group."""
        return self._call("GET", ("/iam/groups/{name}", group,))

    def delete_group(self, group: str) -> Any:
        """Delete a group."""
        return self._call("DELETE", ("/iam/groups/{name}", group,))

    def add_group_member(self, group: str, *, user: str) -> Any:
        """Add a member."""
        return self._call("POST", ("/iam/groups/{name}/members", group,), body={"user": user})

    def remove_group_member(self, group: str, user: str) -> Any:
        """Remove a member."""
        return self._call("DELETE", ("/iam/groups/{name}/members/{user}", group, user,))

    def attach_group_policy(self, group: str, *, policy: str) -> Any:
        """Attach a policy."""
        return self._call("POST", ("/iam/groups/{name}/policies", group,), body={"policy": policy})

    def detach_group_policy(self, group: str, policy: str) -> Any:
        """Detach a policy."""
        return self._call("DELETE", ("/iam/groups/{name}/policies/{policy}", group, policy,))

    def list_policies(self) -> Any:
        """List policies."""
        return self._call("GET", ("/iam/policies",))

    def set_policy(self, *, name: str, document: str) -> Any:
        """Create or change a policy."""
        return self._call("POST", ("/iam/policies",), body={"name": name, "document": document})

    def get_policy(self, policy: str) -> Any:
        """A policy with its versions."""
        return self._call("GET", ("/iam/policies/{name}", policy,))

    def delete_policy(self, policy: str) -> Any:
        """Delete a policy."""
        return self._call("DELETE", ("/iam/policies/{name}", policy,))

    def validate_policy(self, *, document: str) -> dict:
        """Check a document without saving."""
        return self._call("POST", ("/iam/policy-check",), body={"document": document})

    def get_policy_catalogue(self) -> Any:
        """Known actions, conditions and operators."""
        return self._call("GET", ("/iam/policy-catalogue",))

    def simulate_policy(self, *, user: str, action: str, resource: str, context: dict = _UNSET) -> dict:
        """Would this request be allowed?"""
        return self._call("POST", ("/iam/simulate",), body={"user": user, "action": action, "resource": resource, "context": context})

    def list_identity_providers(self) -> Any:
        """List providers."""
        return self._call("GET", ("/iam/identity-providers",))

    def create_identity_provider(self, *, display_name: str, enabled: bool, issuer: str, client_id: str, scopes: list, username_claim: str, create_users: bool, id_: str = _UNSET, client_secret: str = _UNSET, groups_claim: str = _UNSET, group_mappings: dict = _UNSET, default_groups: list = _UNSET, remove_client_secret: bool = _UNSET) -> Any:
        """Add a provider."""
        return self._call("POST", ("/iam/identity-providers",), body={"display_name": display_name, "enabled": enabled, "issuer": issuer, "client_id": client_id, "scopes": scopes, "username_claim": username_claim, "create_users": create_users, "id": id_, "client_secret": client_secret, "groups_claim": groups_claim, "group_mappings": group_mappings, "default_groups": default_groups, "remove_client_secret": remove_client_secret})

    def get_identity_provider(self, provider: str) -> dict:
        """A provider."""
        return self._call("GET", ("/iam/identity-providers/{id}", provider,))

    def update_identity_provider(self, provider: str, *, display_name: str, enabled: bool, issuer: str, client_id: str, scopes: list, username_claim: str, create_users: bool, id_: str = _UNSET, client_secret: str = _UNSET, groups_claim: str = _UNSET, group_mappings: dict = _UNSET, default_groups: list = _UNSET, remove_client_secret: bool = _UNSET) -> Any:
        """Change a provider."""
        return self._call("PUT", ("/iam/identity-providers/{id}", provider,), body={"display_name": display_name, "enabled": enabled, "issuer": issuer, "client_id": client_id, "scopes": scopes, "username_claim": username_claim, "create_users": create_users, "id": id_, "client_secret": client_secret, "groups_claim": groups_claim, "group_mappings": group_mappings, "default_groups": default_groups, "remove_client_secret": remove_client_secret})

    def delete_identity_provider(self, provider: str) -> Any:
        """Remove a provider."""
        return self._call("DELETE", ("/iam/identity-providers/{id}", provider,))

    def test_identity_provider(self, *, issuer: str) -> Any:
        """Read a provider's configuration."""
        return self._call("POST", ("/iam/identity-provider-test",), body={"issuer": issuer})

    def get_security_overview(self) -> Any:
        """Findings for the security center."""
        return self._call("GET", ("/security/overview",))

    def list_access_keys(self) -> dict:
        """Every access key."""
        return self._call("GET", ("/security/keys",))

    def list_sessions(self) -> Any:
        """Every open session."""
        return self._call("GET", ("/security/sessions",))

    def get_system_info(self) -> Any:
        """Version and disks of this node."""
        return self._call("GET", ("/system/info",))

    def get_cluster(self) -> dict:
        """Nodes, disks and repairs."""
        return self._call("GET", ("/cluster",))

    def declare_disk_lost(self, *, disk_id: str) -> Any:
        """Declare a missing disk lost."""
        return self._call("POST", ("/cluster/lost-disks",), body={"disk_id": disk_id})

    def remove_node(self, node: str) -> Any:
        """Remove a stopped node."""
        return self._call("DELETE", ("/cluster/nodes/{id}", node,))

    def start_disk_check(self) -> Any:
        """Check all stored data now."""
        return self._call("POST", ("/cluster/scrub",))

    def set_rebalancing(self, *, running: bool) -> Any:
        """Start or stop moving data to disks and nodes that were added."""
        return self._call("POST", ("/cluster/rebalance",), body={"running": running})
