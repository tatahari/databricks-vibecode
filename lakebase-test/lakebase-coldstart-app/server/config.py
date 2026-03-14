"""
Dual-mode authentication for Databricks Apps.
Detects whether running inside a Databricks App or locally.
"""

import os
from databricks.sdk import WorkspaceClient

IS_DATABRICKS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

# Lakebase endpoint constants
LAKEBASE_ENDPOINT_NAME = "projects/sreebase/branches/production/endpoints/primary"
LAKEBASE_ENDPOINT_HOST = "ep-gentle-fog-d2inpl41.database.us-east-1.cloud.databricks.com"
WORKSPACE_ID = "7474644659735139"
DATABASE_NAME = "sreebase_app"

# Read replica endpoint (for cold start demo — scales to zero with 60s timeout)
READ_REPLICA_ENDPOINT_NAME = "projects/sreebase/branches/production/endpoints/read-replica-1"
READ_REPLICA_ENDPOINT_HOST = "ep-dark-sky-d2i231x1.database.us-east-1.cloud.databricks.com"

DATA_API_BASE = (
    f"https://{LAKEBASE_ENDPOINT_HOST}/api/2.0/workspace/{WORKSPACE_ID}/rest/{DATABASE_NAME}"
)


def get_workspace_client() -> WorkspaceClient:
    """Get a WorkspaceClient configured for the current environment."""
    if IS_DATABRICKS_APP:
        return WorkspaceClient()
    else:
        profile = os.environ.get("DATABRICKS_PROFILE", "fe-vm-sree-lakebase")
        return WorkspaceClient(profile=profile)


def get_oauth_token() -> str:
    """Get an OAuth token for API calls."""
    client = get_workspace_client()
    # First try direct token access
    if client.config.token:
        return client.config.token
    # Fall back to authenticate() which returns headers dict
    headers = client.config.authenticate()
    if headers and "Authorization" in headers:
        return headers["Authorization"].replace("Bearer ", "")
    raise Exception("Failed to get OAuth token")


def get_workspace_host() -> str:
    """Get the workspace host URL with https:// prefix."""
    if IS_DATABRICKS_APP:
        host = os.environ.get("DATABRICKS_HOST", "")
        if host and not host.startswith("http"):
            host = f"https://{host}"
        return host
    client = get_workspace_client()
    return client.config.host.rstrip("/")
