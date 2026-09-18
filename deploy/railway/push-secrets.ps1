# Run this yourself, from a machine with the Strongbox PowerShell module and
# the Railway CLI (`railway login` already done). Pushes the ingest-api
# secrets already stored in Strongbox to the Railway service's environment
# variables. Doesn't touch DATABASE_URL -- that's provisioned by Railway's
# own Postgres plugin, not this script.
#
#   pwsh deploy/railway/push-secrets.ps1

$ErrorActionPreference = "Stop"

$RailwayProjectId = "b48ecdbb-5720-4576-ba51-b62746bad128"
$RailwayService = "ingest-api"
$RailwayEnvironment = "production"

# Strongbox secret names match the env var names they came from.
$SecretNames = @(
    "INGEST_API_KEY",
    "INGEST_COLLECTOR_KEY",
    "UI_PASSWORD",
    "UI_SESSION_SECRET"
)

foreach ($name in $SecretNames) {
    $value = Get-StrongboxSecret -Name $name
    railway variables set "$name=$value" `
        --service $RailwayService `
        --project $RailwayProjectId `
        --environment $RailwayEnvironment `
        --skip-deploys
    Write-Host "Set $name from Strongbox."
}

Write-Host "Done. Redeploy ingest-api for the new values to take effect."
