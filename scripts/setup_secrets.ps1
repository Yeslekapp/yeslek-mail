param(

    [Parameter(Mandatory = $true)]
    [string]$ProjectId

)

$ErrorActionPreference = "Stop"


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
# Generate secure random value
# ---------------------------

function New-RandomSecret {

    $bytes = New-Object byte[] 32

    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()

    try {

        $generator.GetBytes($bytes)

        return (
            [BitConverter]::ToString($bytes)
        ).Replace("-", "").ToLowerInvariant()

    }
    finally {

        $generator.Dispose()

        [Array]::Clear(
            $bytes,
            0,
            $bytes.Length
        )

    }

}


# ---------------------------
# Read secret without displaying
# ---------------------------

function Read-SecretValue {

    param(
        [string]$Prompt
    )

    $secure = Read-Host $Prompt -AsSecureString

    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR(
        $secure
    )

    try {

        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR(
            $pointer
        )

    }
    finally {

        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR(
            $pointer
        )

    }

}


# ---------------------------
# Create missing secret
# ---------------------------

function Ensure-Secret {

    param(

        [string]$Name,

        [string]$Prompt,

        [switch]$Generate

    )

    $existing = & gcloud secrets list `
        "--project=$ProjectId" `
        "--filter=name=$Name" `
        "--format=value(name)"

    if ($LASTEXITCODE -ne 0) {

        throw "Unable to list secrets."

    }

    if ($existing) {

        $versions = & gcloud secrets versions list $Name `
            "--project=$ProjectId" `
            "--filter=state=ENABLED" `
            "--format=value(name)" `
            "--limit=1"

        if ($LASTEXITCODE -ne 0) {

            throw "Unable to inspect secret versions."

        }

        if ($versions) {

            Write-Host "$Name already exists."

            return

        }

    }
    else {

        Invoke-GCloud -Arguments @(

            "secrets",

            "create",

            $Name,

            "--project=$ProjectId",

            "--replication-policy=automatic"

        )

    }

    if ($Generate) {

        $value = New-RandomSecret

    }
    else {

        $value = Read-SecretValue `
            -Prompt $Prompt

    }

    if ([string]::IsNullOrWhiteSpace($value)) {

        throw "Secret value cannot be empty."

    }

    # ---------------------------
    # Upload through standard input
    # ---------------------------

    $processInfo = New-Object System.Diagnostics.ProcessStartInfo

    $processInfo.FileName = "cmd.exe"

    $processInfo.Arguments = "/d /c gcloud secrets versions add $Name --project=$ProjectId --data-file=-"

    $processInfo.UseShellExecute = $false

    $processInfo.RedirectStandardInput = $true

    $process = New-Object System.Diagnostics.Process

    $process.StartInfo = $processInfo

    try {

        [void]$process.Start()

        $bytes = [System.Text.Encoding]::UTF8.GetBytes(
            $value
        )

        $process.StandardInput.BaseStream.Write(
            $bytes,
            0,
            $bytes.Length
        )

        $process.StandardInput.Close()

        $process.WaitForExit()

        if ($process.ExitCode -ne 0) {

            throw "Unable to upload secret."

        }

        Write-Host "$Name configured successfully."

    }
    finally {

        if ($null -ne $bytes) {

            [Array]::Clear(
                $bytes,
                0,
                $bytes.Length
            )

        }

        $value = $null

        $process.Dispose()

    }

}


# ---------------------------
# Validate project identifier
# ---------------------------

if ($ProjectId -notmatch '^[a-z][a-z0-9-]{4,28}[a-z0-9]$') {

    throw "Invalid Google Cloud project ID."

}


# ---------------------------
# Enable required APIs
# ---------------------------

Invoke-GCloud -Arguments @(

    "services",

    "enable",

    "secretmanager.googleapis.com",

    "run.googleapis.com",

    "cloudbuild.googleapis.com",

    "artifactregistry.googleapis.com",

    "sqladmin.googleapis.com",

    "compute.googleapis.com",

    "--project=$ProjectId"

)


# ---------------------------
# Application secrets
# ---------------------------

Ensure-Secret `
    -Name "yeslek-mail-secret-key" `
    -Generate

Ensure-Secret `
    -Name "yeslek-mail-otp-pepper" `
    -Generate


# ---------------------------
# PostgreSQL secret
# ---------------------------

Ensure-Secret `
    -Name "yeslek-mail-db-password" `
    -Prompt "Existing Cloud SQL user password"


# ---------------------------
# Redis secrets
# ---------------------------

Ensure-Secret `
    -Name "yeslek-mail-redis-url" `
    -Prompt "Redis connection URL"

Ensure-Secret `
    -Name "yeslek-mail-celery-broker" `
    -Prompt "Celery Redis broker URL"


# ---------------------------
# SMTP secrets
# ---------------------------

Ensure-Secret `
    -Name "yeslek-mail-smtp-username" `
    -Prompt "SMTP username"

Ensure-Secret `
    -Name "yeslek-mail-smtp-password" `
    -Prompt "SMTP password"


# ---------------------------
# Completed
# ---------------------------

Write-Host ""

Write-Host "Yeslek Mail secrets are configured."