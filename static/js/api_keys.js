"use strict";


// ---------------------------
// API keys module
// ---------------------------

document.addEventListener("DOMContentLoaded", () => {

    const page = document.querySelector(".api-keys-page");

    if (!page) {
        return;
    }


    // ---------------------------
    // Copy API key
    // ---------------------------

    page.querySelectorAll(
        "[data-copy-target]"
    ).forEach((button) => {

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

                const value = target.value
                    || target.textContent.trim();

                await navigator.clipboard.writeText(value);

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
    // Form protection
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
    // Clear displayed secret
    // ---------------------------

    const secretPage = document.querySelector(
        "[data-secret-page]"
    );

    const secretInput = document.getElementById(
        "api-secret"
    );

    function clearSecret() {

        if (secretInput) {

            secretInput.value = "";

            secretInput.defaultValue = "";

            secretInput.removeAttribute("value");

        }

    }

    if (secretPage) {

        page.querySelectorAll(
            "[data-finish]"
        ).forEach((link) => {

            link.addEventListener(
                "click",
                clearSecret
            );

        });

        window.addEventListener(
            "pagehide",
            clearSecret
        );

    }


    // ---------------------------
    // Restore navigation state
    // ---------------------------

    window.addEventListener("pageshow", (event) => {

        if (event.persisted && secretPage) {

            clearSecret();

            window.location.replace(
                secretPage.dataset.returnUrl
            );

            return;

        }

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