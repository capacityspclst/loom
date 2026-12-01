# Workday

HR questions: "how many vacation days does Casey have", "who is in the IT organization", plus custom reports.

## In Workday

1. Create an **Integration System User** (ISU) and an integration security group. Grant it only the domains the actions need, for example *Worker Data: Public Worker Reports* and *Time Off*.
2. Run the task **Register API Client for Integrations**:
   - Select the scopes that match those domains (Staffing, Time Off and Leave).
   - Tick **Non-Expiring Refresh Tokens**.
3. On the API client, choose **Manage Refresh Tokens for Integrations** for the ISU and generate a refresh token.
4. Note the client ID, client secret, refresh token, tenant name and REST API host. The **View API Clients** task shows the endpoints.
5. For custom reports: share each report with the ISU's security group and tick **Enable As Web Service**.

## In Posterra

1. Enter the host (for example `https://wd2-impl-services1.workday.com`), the tenant, the client ID, the secret and the refresh token.
2. Under **Custom reports agents may run**, list each report as `owner/Report_Name`.

Basic auth with the ISU (`isu_name@tenant` and its password) also works for tenants that don't use API clients.
