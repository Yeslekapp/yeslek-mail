param(

    [Parameter(Mandatory = $true)]
    [string]$ProjectId,

    [string]$Region = "europe-west1",

    [string]$JobName = "yeslek-mail-migrate"

)

$ErrorActionPreference = "Stop"


# ---------------------------
# Inspect migration job
# ---------------------------

gcloud run jobs describe $JobName `
    "--project=$ProjectId" `
    "--region=$Region" `
    "--format=value(metadata.name)"

if ($LASTEXITCODE -ne 0) {

    throw "Migration job is unavailable."

}


# ---------------------------
# Confirm migration
# ---------------------------

Write-Host ""

Write-Host "Project: $ProjectId"

Write-Host "Region: $Region"

Write-Host "Migration job: $JobName"

Write-Host ""

Write-Host "Verify the database backup before continuing."

$Confirmation = Read-Host "Apply database migrations? [y/N]"

if ($Confirmation -ne "y") {

    Write-Host "Migration cancelled."

    exit 0

}


# ---------------------------
# Execute migrations
# ---------------------------

gcloud run jobs execute $JobName `
    "--project=$ProjectId" `
    "--region=$Region" `
    --wait `
    --quiet

if ($LASTEXITCODE -ne 0) {

    throw "Database migration failed."

}


# ---------------------------
# Migration executions
# ---------------------------

gcloud run jobs executions list `
    "--job=$JobName" `
    "--project=$ProjectId" `
    "--region=$Region" `
    --limit=5

if ($LASTEXITCODE -ne 0) {

    throw "Unable to list migration executions."

}

Write-Host ""

Write-Host "Database migration completed."