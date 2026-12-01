# Salesforce

CRM questions and updates: "which opportunities close this month", "open a case for Initech about their invoice".

## In Salesforce

1. Create an integration user with the **Salesforce Integration** user license and the **Salesforce API Only System Integrations** profile. Give it permission sets covering only the objects agents need.
2. In Setup, create an **External Client App** (or a Connected App):
   - Turn on OAuth with the scope `api`.
   - Turn on **Enable Client Credentials Flow**.
3. In the app's policies, set **Run As** to the integration user.
4. Note the consumer key, the consumer secret and your **My Domain** URL. The client credentials flow doesn't work with `login.salesforce.com`.

## In Posterra

1. Enter the My Domain URL, the consumer key and the consumer secret.
2. **Objects agents may use** limits SOQL, search and record actions to the objects you list. Leave it empty to allow everything the integration user can see.
