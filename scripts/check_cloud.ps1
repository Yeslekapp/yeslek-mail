param(

    [Parameter(Mandatory = $true)]
    [string]$ProjectId,

    [string]$Region = "europe-west1",

    [string]$Service = "yeslek-mail",

    [string]$Domain = "https://mail.yeslek.com",

    [switch]$Promote

)

$ErrorActionPreference = "Stop"


# ---------------------------
# Check HTTP endpoint
# ---------------------------

function Test-Endpoint {

    param(

        [string]$Url,

        [string]$ExpectedStatus = ""

    )

    $Response = Invoke-WebRequest `
        -Uri $Url `
        -Method Get `
        -TimeoutSec 30 `
        -UseBasicParsing

    if ($Response.StatusCode -ne 200) {

        throw "Unexpected HTTP response: $Url"

    }

    if ($ExpectedStatus) {

        $Payload = $Response.Content | ConvertFrom-Json

        if ($Payload.status -ne $ExpectedStatus) {

            throw "Unexpected application status: $Url"

        }

    }

    Write-Host "OK: $Url"

}


# ---------------------------
# Retrieve Cloud Run service
# ---------------------------

$RawService = & gcloud run services describe $Service `
    "--project=$ProjectId" `
    "--region=$Region" `
    --format=json

if ($LASTEXITCODE -ne 0) {

    throw "Unable to retrieve Cloud Run service."

}

$ServiceData = $RawService | ConvertFrom-Json


# ---------------------------
# Locate candidate revision
# ---------------------------

$Candidate = $ServiceData.status.traffic |

    Where-Object {

        $_.tag -eq "candidate"

    } |

    Select-Object -First 1

if (!$Candidate -or !$Candidate.url) {

    throw "Candidate revision not found."

}

$CandidateUrl = $Candidate.url.TrimEnd("/")

$Revision = $Candidate.revisionName

if (!$Revision) {

    throw "Candidate revision identifier is missing."

}

Write-Host ""

Write-Host "Candidate revision: $Revision"

Write-Host "Candidate URL: $CandidateUrl"

Write-Host ""


# ---------------------------
# Health and readiness
# ---------------------------

Test-Endpoint `
    -Url "$CandidateUrl/health" `
    -ExpectedStatus "ok"

Test-Endpoint `
    -Url "$CandidateUrl/ready" `
    -ExpectedStatus "ready"

Test-Endpoint `
    -Url "$CandidateUrl/auth/login"


# ---------------------------
# Display revision information
# ---------------------------

gcloud run revisions describe $Revision `
    "--project=$ProjectId" `
    "--region=$Region" `
    "--format=yaml(metadata.name,status.conditions)"

if ($LASTEXITCODE -ne 0) {

    throw "Unable to inspect candidate revision."

}


# ---------------------------
# Manual validation
# ---------------------------

Write-Host ""

Write-Host "Candidate HTTP checks passed."

Write-Host "Test real OTP login before promoting traffic."

Write-Host "$CandidateUrl/auth/login"

if (!$Promote) {

    exit 0

}


# ---------------------------
# Confirm public traffic switch
# ---------------------------

$Confirmation = Read-Host "Promote $Revision to 100 percent traffic? [y/N]"

if ($Confirmation -ne "y") {

    Write-Host "Traffic promotion cancelled."

    exit 0

}


# ---------------------------
# Promote tested revision
# ---------------------------

gcloud run services update-traffic $Service `
    "--project=$ProjectId" `
    "--region=$Region" `
    "--to-revisions=$Revision=100" `
    --quiet

if ($LASTEXITCODE -ne 0) {

    throw "Traffic promotion failed."

}


# ---------------------------
# Verify public website
# ---------------------------

$Domain = $Domain.TrimEnd("/")

Test-Endpoint `
    -Url "$Domain/health" `
    -ExpectedStatus "ok"

Test-Endpoint `
    -Url "$Domain/ready" `
    -ExpectedStatus "ready"

Test-Endpoint `
    -Url "$Domain/auth/login"

Write-Host ""

Write-Host "Yeslek Mail public website is responding."