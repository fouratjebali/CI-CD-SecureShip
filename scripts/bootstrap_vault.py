"""Seed a development Vault with a narrowly scoped application role."""

import secrets
import hvac


def bootstrap(client, database_url):
    if "secret/" not in client.sys.list_mounted_secrets_engines()["data"]:
        client.sys.enable_secrets_engine("kv", path="secret", options={"version": "2"})
    try:
        app_secrets = client.secrets.kv.v2.read_secret_version(
            path="secureship/app", raise_on_deleted_version=True,
        )["data"]["data"]
    except hvac.exceptions.InvalidPath:
        app_secrets = {}
    api_key = app_secrets.get("api_key") or secrets.token_urlsafe(32)
    for path, data in {
        "secureship/db": {"url": database_url},
        "secureship/app": {
            "api_key": api_key,
        },
    }.items():
        client.secrets.kv.v2.create_or_update_secret(path=path, secret=data)
    if "approle/" not in client.sys.list_auth_methods()["data"]:
        client.sys.enable_auth_method("approle")
    client.sys.create_or_update_policy(
        "secureship-app",
        '\n'.join(
            f'path "secret/data/secureship/{path}" {{ capabilities = ["read"] }}'
            for path in ("db", "app")
        ),
    )
    client.auth.approle.create_or_update_approle(
        "secureship-app", token_policies=["secureship-app"],
        token_ttl="1h", token_max_ttl="4h", secret_id_ttl="24h",
    )
    role_id = client.auth.approle.read_role_id("secureship-app")["data"]["role_id"]
    secret_id = client.auth.approle.generate_secret_id("secureship-app")["data"]["secret_id"]
    return {"VAULT_ROLE_ID": role_id, "VAULT_SECRET_ID": secret_id, "SECURESHIP_API_KEY": api_key}


if __name__ == "__main__":
    import json
    import sys

    data = json.load(sys.stdin)
    client = hvac.Client(url=data["vault_addr"], token=data["vault_token"], timeout=5)
    print(json.dumps(bootstrap(client, data["database_url"])))
