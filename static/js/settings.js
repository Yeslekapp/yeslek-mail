"use strict";


// ---------------------------
// Settings initialization
// ---------------------------

document.addEventListener("DOMContentLoaded", () => {

    const page = document.querySelector(".settings-page");

    if (!page) {

        return;

    }

    initializeSettingsForms(page);

    initializeDeletionCode(page);

});


// ---------------------------
// Secure form submission
// ---------------------------

function initializeSettingsForms(page) {

    page.querySelectorAll("form").forEach((form) => {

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

            if (form.dataset.download === "true") {

                return;

            }

            form.dataset.submitting = "true";

            form.querySelectorAll(
                'button[type="submit"]:not(:disabled)'
            ).forEach((button) => {

                button.dataset.locked = "true";

                button.disabled = true;

            });

        });

    });

    window.addEventListener("pageshow", () => {

        page.querySelectorAll("form").forEach((form) => {

            delete form.dataset.submitting;

            form.querySelectorAll(
                '[data-locked="true"]'
            ).forEach((button) => {

                button.disabled = false;

                delete button.dataset.locked;

            });

        });

    });

}


// ---------------------------
// Normalize OTP input
// ---------------------------

function initializeDeletionCode(page) {

    const input = page.querySelector(".settings-otp");

    if (!input) {

        return;

    }

    input.addEventListener("input", () => {

        input.value = input.value
            .replace(/[^0-9]/g, "")
            .slice(0, 6);

    });

}