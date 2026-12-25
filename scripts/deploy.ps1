param(

    [Parameter(Mandatory = $true)]
    [string]$ProjectId,

    [Parameter(Mandatory = $true)]
    [string]$InstanceConnectionName,

    [Parameter(Mandatory = $true)]
    [string]$SmtpHost,

    [Parameter(Mandatory = $true)]
    [string]$SmtpFromEmail,

    [string]$Region = "europe-west1",

    [string]$DbName = "yeslek_mail",

    [string]$DbUser = "yeslek_mail",

    [string]$VpcNetwork = "",

    [string]$VpcSubnet = "",

    [string]$SecretVersion = "latest",

    [int]$SmtpPort = 587

)

$ErrorActionPreference = "Stop"


# ---------------------------
# Project directory
# ---------------------------

$Root = Split-Path $PSScriptRoot -Parent

Set-Location $Root


# ---------------------------
# Google Cloud configuration
# ---------------------------

$Service = "yeslek-mail"

$Repository = "yeslek-mail"

$RuntimeAccount = "yeslek-mail-runtime"

$RuntimeEmail = "$RuntimeAccount@$ProjectId.iam.gserviceaccount.com"


# ---------------------------
# Google Cloud command
# ---------------------------

function Invoke-GCloud {

    param(
        [string[]]$Arguments
    )

    & gcloud @Arguments

    if ($LASTEXITCODE -ne 0) {

        throw "Google Cloud command failed."

    }

}


# ---------------------------
# Validate deployment
# ---------------------------

if ($ProjectId -notmatch '^[a-z][a-z0-9-]{4,28}[a-z0-9]$') {

    throw "Invalid project ID."

}

if ($InstanceConnectionName -notmatch '^[a-zA-Z0-9-]+:[a-zA-Z0-9-]+:[a-zA-Z0-9-]+$') {

    throw "Invalid Cloud SQL connection name."

}

if ($SmtpHost -notmatch '^[a-zA-Z0-9.-]+$') {

    throw "Invalid SMTP hostname."

}

if ($SmtpFromEmail -notmatch '^[a-zA-Z0-9._+%-]+@[a-zA-Z0-9.-]+$') {

    throw "Invalid SMTP sender."

}

if ($SmtpPort -lt 1 -or $SmtpPort -gt 65535) {

    throw "Invalid SMTP port."

}

if ([bool]$VpcNetwork -ne [bool]$VpcSubnet) {

    throw "Both VPC network and subnet are required."

}

foreach ($value in @(

    $Region,

    $DbName,

    $DbUser,

    $VpcNetwork,

    $VpcSubnet,

    $SecretVersion

)) {

    if ($value -notmatch '^[a-zA-Z0-9_./-]*$') {

        throw "Invalid deployment parameter."

    }

}


# ---------------------------
# Required project files
# ---------------------------

$RequiredFiles = @(

    "app.py",

    "config.py",

    "extensions.py",

    "Dockerfile",

    ".dockerignore",

    ".gcloudignore",

    "cloudbuild.yaml",

    "gunicorn.conf.py",

    "requirements.txt",

    "migrations/env.py",

    "l10n/fr.json",

    "l10n/en.json"

)

foreach ($file in $RequiredFiles) {

    if (!(Test-Path $file -PathType Leaf)) {

        throw "Missing required file: $file"

    }

}

$MigrationFiles = @(

    Get-ChildItem `
        -Path "migrations/versions" `
        -Filter "*.py" `
        -File `
        -ErrorAction SilentlyContinue |

    Where-Object {

        $_.Name -ne "__init__.py"

    }

)

if ($MigrationFiles.Count -eq 0) {

    throw "No Alembic migration revisions found."

}


# ---------------------------
# Validate Python syntax
# ---------------------------

python -m compileall -q `
    app.py `
    config.py `
    extensions.py `
    routes `
    models `
    repositories `
    services `
    forms `
    workers `
    migrations

if ($LASTEXITCODE -ne 0) {

    throw "Python syntax verification failed."

}


# ---------------------------
# Validate translations
# ---------------------------

python -m json.tool l10n/fr.json > $null

if ($LASTEXITCODE -ne 0) {

    throw "Invalid French translations."

}

python -m json.tool l10n/en.json > $null

if ($LASTEXITCODE -ne 0) {

    throw "Invalid English translations."

}


# ---------------------------
# Artifact Registry
# ---------------------------

$Repositories = & gcloud artifacts repositories list `
    "--project=$ProjectId" `
    "--location=$Region" `
    "--format=value(name)"

if ($LASTEXITCODE -ne 0) {

    throw "Unable to list Artifact Registry repositories."

}

$RepositoryExists = $Repositories | Where-Object {

    $_ -eq $Repository -or $_ -like "*/$Repository"

}

if (!$RepositoryExists) {

    Invoke-GCloud -Arguments @(

        "artifacts",

        "repositories",

        "create",

        $Repository,

        "--project=$ProjectId",

        "--location=$Region",

        "--repository-format=docker",

        "--description=Yeslek Mail Docker images"

    )

}


# ---------------------------
# Runtime service account
# ---------------------------

$Accounts = & gcloud iam service-accounts list `
    "--project=$ProjectId" `
    "--format=value(email)"

if ($LASTEXITCODE -ne 0) {

    throw "Unable to list service accounts."

}

if ($RuntimeEmail -notin $Accounts) {

    Invoke-GCloud -Arguments @(

        "iam",

        "service-accounts",

        "create",

        $RuntimeAccount,

        "--project=$ProjectId",

        "--display-name=Yeslek Mail Runtime"

    )

}


# ---------------------------
# Cloud SQL permission
# ---------------------------

Invoke-GCloud -Arguments @(

    "projects",

    "add-iam-policy-binding",

    $ProjectId,

    "--member=serviceAccount:$RuntimeEmail",

    "--role=roles/cloudsql.client",

    "--condition=None",

    "--quiet"

)


# ---------------------------
# Secret Manager permissions
# ---------------------------

$Secrets = @(

    "yeslek-mail-secret-key",

    "yeslek-mail-otp-pepper",

    "yeslek-mail-db-password",

    "yeslek-mail-redis-url",

    "yeslek-mail-celery-broker",

    "yeslek-mail-smtp-username",

    "yeslek-mail-smtp-password"

)

foreach ($secret in $Secrets) {

    Invoke-GCloud -Arguments @(

        "secrets",

        "add-iam-policy-binding",

        $secret,

        "--project=$ProjectId",

        "--member=serviceAccount:$RuntimeEmail",

        "--role=roles/secretmanager.secretAccessor",

        "--condition=None",

        "--quiet"

    )

}


# ---------------------------
# Cloud Build substitutions
# ---------------------------

$Substitutions = @(

    "_REGION=$Region",

    "_SERVICE=$Service",

    "_REPOSITORY=$Repository",

    "_MIGRATION_JOB=yeslek-mail-migrate",

    "_INSTANCE_CONNECTION_NAME=$InstanceConnectionName",

    "_DB_NAME=$DbName",

    "_DB_USER=$DbUser",

    "_RUNTIME_SERVICE_ACCOUNT=$RuntimeEmail",

    "_VPC_NETWORK=$VpcNetwork",

    "_VPC_SUBNET=$VpcSubnet",

    "_SMTP_HOST=$SmtpHost",

    "_SMTP_PORT=$SmtpPort",

    "_SMTP_FROM_EMAIL=$SmtpFromEmail",

    "_SECRET_VERSION=$SecretVersion"

) -join ","


# ---------------------------
# Confirm deployment
# ---------------------------

Write-Host ""

Write-Host "Project: $ProjectId"

Write-Host "Service: $Service"

Write-Host "Region: $Region"

Write-Host "Cloud SQL: $InstanceConnectionName"

Write-Host "Database: $DbName"

Write-Host ""

Write-Host "Database migrations will be executed."

Write-Host "Public traffic will remain unchanged."

$Confirmation = Read-Host "Continue deployment? [y/N]"

if ($Confirmation -ne "y") {

    Write-Host "Deployment cancelled."

    exit 0

}


# ---------------------------
# Submit Cloud Build
# ---------------------------

Invoke-GCloud -Arguments @(

    "builds",

    "submit",

    ".",

    "--project=$ProjectId",

    "--config=cloudbuild.yaml",

    "--substitutions=$Substitutions"

)


# ---------------------------
# Show deployment
# ---------------------------

Invoke-GCloud -Arguments @(

    "run",

    "services",

    "describe",

    $Service,

    "--project=$ProjectId",

    "--region=$Region",

    "--format=yaml(status.url,status.latestCreatedRevisionName,status.latestReadyRevisionName,status.traffic)"

)

Write-Host ""

Write-Host "Candidate revision deployed."

Write-Host "Run scripts/check_cloud.ps1 before switching traffic."