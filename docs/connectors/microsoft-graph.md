# Microsoft Entra ID (Microsoft Graph)

People and groups for agents: "who is Sam's manager", "is Riley in the VPN group", "add Sam to the Posterra Builders group".

## In Entra ID

1. Open **App registrations** and choose **New registration**. Name it `Posterra` and make it single tenant. You can reuse the app registration you made for Entra ID sign-in.
2. Under **Certificates & secrets**, create a client secret.
3. Under **API permissions**, add these Microsoft Graph **application** permissions, then grant admin consent:
   - Read actions: `User.Read.All` and `GroupMember.Read.All`.
   - Only if you'll allow changes: `GroupMember.ReadWrite.All`. Prefer limiting changes to a few groups with role-assignable groups or administrative units.
   - For the [AI estate](../ai-estate.md) scan: `Application.Read.All` and `DelegatedPermissionGrant.Read.All`, plus `AuditLog.Read.All` for sign-in logs (needs Entra ID P1 or P2). To block an AI app's sign-in from Posterra: `Application.ReadWrite.All`.
4. Note the **Directory (tenant) ID** and the **Application (client) ID**.

## In Posterra

Go to **Connections**, choose **Add a connection** and pick **Microsoft Entra ID**. Enter the tenant ID, the client ID and the secret. For national clouds, also change **Graph URL** and **Sign-in URL**.

## Entra ID sign-in, same app

The **Entra ID sign-in** tab on the Connections page sets up Entra ID as a sign-in option in Keycloak, so you don't need to change the Helm values ([runbook](../runbooks/entra-id.md)).

1. Choose **Same as the Entra ID connection** to reuse this app registration.
2. Add the redirect URI the tab shows to the app (Web platform).
3. Add the groups claim to the app.
4. Map Entra ID group object IDs to Posterra roles.
