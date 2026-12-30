"use strict";


// ---------------------------
// Administrator interface
// ---------------------------

document.addEventListener("DOMContentLoaded", () => {

    const sidebar = document.getElementById(
        "admin-sidebar"
    );

    const toggle = document.querySelector(
        "[data-admin-menu]"
    );

    const overlay = document.querySelector(
        "[data-admin-overlay]"
    );


    // ---------------------------
    // Mobile navigation
    // ---------------------------

    function closeMenu() {

        if (!sidebar || !toggle || !overlay) {

            return;

        }

        sidebar.classList.remove("is-open");

        toggle.setAttribute(
            "aria-expanded",
            "false"
        );

        overlay.hidden = true;

    }


    function openMenu() {

        if (!sidebar || !toggle || !overlay) {

            return;

        }

        sidebar.classList.add("is-open");

        toggle.setAttribute(
            "aria-expanded",
            "true"
        );

        overlay.hidden = false;

    }


    if (toggle && sidebar) {

        toggle.addEventListener("click", () => {

            if (sidebar.classList.contains("is-open")) {

                closeMenu();

            } else {

                openMenu();

            }

        });

    }


    if (overlay) {

        overlay.addEventListener(
            "click",
            closeMenu
        );

    }


    if (sidebar) {

        sidebar.querySelectorAll("a").forEach((link) => {

            link.addEventListener(
                "click",
                closeMenu
            );

        });

    }


    document.addEventListener("keydown", (event) => {

        if (event.key === "Escape") {

            const wasOpen = sidebar?.classList.contains(
                "is-open"
            );

            closeMenu();

            if (wasOpen) {

                toggle?.focus();

            }

        }

    });


    window.addEventListener("resize", () => {

        if (window.innerWidth >= 768) {

            closeMenu();

        }

    });


    // ---------------------------
    // Secure form confirmation
    // ---------------------------

    document.querySelectorAll("form").forEach((form) => {

        form.addEventListener("submit", (event) => {

            if (event.defaultPrevented) {

                return;

            }

            if (form.dataset.submitting === "true") {

                event.preventDefault();

                return;

            }

            const confirmation = form.dataset.confirm;

            if (confirmation && !window.confirm(confirmation)) {

                event.preventDefault();

                return;

            }

            if (form.hasAttribute("data-submit-once")) {

                form.dataset.submitting = "true";

                form.querySelectorAll(
                    'button[type="submit"]'
                ).forEach((button) => {

                    button.disabled = true;

                });

            }

        });

    });


    // ---------------------------
    // Restore form navigation
    // ---------------------------

    window.addEventListener("pageshow", () => {

        document.querySelectorAll(
            'form[data-submitting="true"]'
        ).forEach((form) => {

            delete form.dataset.submitting;

            form.querySelectorAll(
                'button[type="submit"]'
            ).forEach((button) => {

                button.disabled = false;

            });

        });

    });


    // ---------------------------
    // TOTP numeric input
    // ---------------------------

    const code = document.querySelector(
        ".admin-mfa-code"
    );

    if (code) {

        code.addEventListener("input", () => {

            code.value = code.value

                .replace(/[^0-9]/g, "")

                .slice(0, 6);

        });

    }

});