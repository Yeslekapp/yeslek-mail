"use strict";


// ---------------------------
// Initialize contacts
// ---------------------------

document.addEventListener("DOMContentLoaded", () => {

    const page = document.querySelector(".contacts-page");

    if (!page) {
        return;
    }

    initializeContactForms(page);

    initializeConsent(page);

    initializeCsvUpload(page);

});


// ---------------------------
// Form protection
// ---------------------------

function initializeContactForms(page) {

    const forms = page.querySelectorAll(
        "form[data-single-submit]"
    );

    forms.forEach((form) => {

        form.addEventListener("submit", (event) => {

            if (form.dataset.submitting === "true") {

                event.preventDefault();

                return;

            }

            const confirmation = form.dataset.confirm;

            if (
                confirmation
                && !window.confirm(confirmation)
            ) {

                event.preventDefault();

                return;

            }

            form.dataset.submitting = "true";

            form.querySelectorAll(
                'button[type="submit"]:not(:disabled)'
            ).forEach((button) => {

                button.dataset.temporaryDisabled = "true";

                button.disabled = true;

            });

        });

    });

    window.addEventListener("pageshow", () => {

        forms.forEach((form) => {

            delete form.dataset.submitting;

            form.querySelectorAll(
                "[data-temporary-disabled]"
            ).forEach((button) => {

                button.disabled = false;

                delete button.dataset.temporaryDisabled;

            });

        });

    });

}


// ---------------------------
// Consent validation
// ---------------------------

function initializeConsent(page) {

    const status = page.querySelector("#consent_status");

    const source = page.querySelector("#consent_source");

    if (!status || !source) {

        return;

    }

    function update() {

        source.required = (
            status.value === "subscribed"
        );

    }

    status.addEventListener("change", update);

    update();

}


// ---------------------------
// CSV file selection
// ---------------------------

function initializeCsvUpload(page) {

    const input = page.querySelector("#file");

    const filename = page.querySelector("#ct-file-name");

    if (!input || !filename) {

        return;

    }

    input.addEventListener("change", () => {

        const file = input.files[0];

        filename.textContent = file ? file.name : "";

    });

}