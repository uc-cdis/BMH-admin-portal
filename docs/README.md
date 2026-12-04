# BRH Admin Portal Infrastructure Documentation

## Overview
![BMH Admin Portal Infrastructure Diagram](./images/full_architecture.png?raw=true "BMH Infrastructure")

> **Note:** this diagram predates the removal of the OCC/DDI account creation lambda and the SSM "Admin VM" steps from the provisioning workflow. It still shows them. See the Backend section below for the current workflow.

## OCC/DDI
Earlier versions of the portal relied on a lambda developed under the OCC/DDI project (see the [occ-data repo](https://github.com/occ-data/ddi-pay-per-compute/tree/main/account_creation_automation/backend)) to create and baseline workspace accounts. The provisioning Step Functions workflow **no longer calls it**, and it does not need to be deployed. Workspace AWS accounts are created outside this system. An administrator supplies the account ID when approving a request, and the workflow then deploys the BRH baseline into that account through the cross-account role.

## Backend
The backend infrastructure for the admin portal implements a REST API which performs many of the tasks required by the UI.
* [Infrastructure Documentation](./backend/developer-backend.md).
* [Deployment Instructions](../bmh_admin_portal_backend/README.md)

## UI
The front-end component is a Next.js application, built as a static export and served from S3 behind CloudFront. It interacts with the backend infrastructure through the REST API.
* [Infrastructure Documentation](./frontend/developer-frontend.md)
* [Deployment Instructions](../workspace_account_manager_ui/README_DEPLOYMENT.md)

## Workspace Infrastructure
During the Workspace provisioning Step Functions State Machine, a set of BRH related resources will be deployed to the target workspace account. The CDK application builds and uploads the files for that deployment as part of the backend deployment (i.e. it doesn't need to be deployed separately as part of this application.)
* [Infrastructure Documentation](./workspace/developer-workspace.md)

## Platform notes
Operational notes that are not specific to one component, such as letting the payment portal VM assume `csoc_adminvm` in another account, are in the [Platform notes](../README.md#platform-notes) section of the root README.
