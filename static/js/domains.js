"use strict";


// ---------------------------
// Domains module
// ---------------------------

document.addEventListener("DOMContentLoaded", () => {

    const page = document.querySelector(".domains-page");

    if (!page) {
        return;
    }


    // ---------------------------
    // Copy DNS records
    // ---------------------------

    const copyButtons = page.querySelectorAll(
        "[data-copy-target]"
    );

    copyButtons.forEach((button) => {

        const originalText = button.textContent.trim();

        let resetTimer = null;

        button.addEventListener("click", async () => {

            const target = document.getElementById(
                button.dataset.copyTarget
            );

            if (!target) {
                return;
            }

            try {

                await navigator.clipboard.writeText(
                    target.textContent.trim()
                );

                button.textContent =
                    button.dataset.copied || originalText;

            } catch {

                button.textContent =
                    button.dataset.copyError || originalText;

            }

            window.clearTimeout(resetTimer);

            resetTimer = window.setTimeout(() => {

                button.textContent = originalText;

            }, 2000);

        });

    });


    // ---------------------------
    // Confirm sensitive actions
    // ---------------------------

    const confirmationForms = page.querySelectorAll(
        "form[data-confirm]"
    );

    confirmationForms.forEach((form) => {

        form.addEventListener("submit", (event) => {

            const message = form.dataset.confirm;

            if (message && !window.confirm(message)) {

                event.preventDefault();

            }

        });

    });


    // ---------------------------
    // Prevent duplicate submission
    // ---------------------------

    const forms = page.querySelectorAll(
        "form[data-submit-once]"
    );

    forms.forEach((form) => {

        form.addEventListener("submit", (event) => {

            if (event.defaultPrevented) {
                return;
            }

            if (form.dataset.submitting === "true") {

                event.preventDefault();

                return;

            }

            form.dataset.submitting = "true";

            form.querySelectorAll(
                'button[type="submit"]'
            ).forEach((button) => {

                if (!button.disabled) {

                    button.dataset.autoDisabled = "true";

                    button.disabled = true;

                }

            });

        });

    });


    // ---------------------------
    // Restore navigation state
    // ---------------------------

    window.addEventListener("pageshow", () => {

        forms.forEach((form) => {

            delete form.dataset.submitting;

            form.querySelectorAll(
                '[data-auto-disabled="true"]'
            ).forEach((button) => {

                button.disabled = false;

                delete button.dataset.autoDisabled;

            });

        });

    });

});