"use strict";

document.addEventListener("DOMContentLoaded", () => {

    // ---------------------------
    // Sidebar
    // ---------------------------

    const sidebar = document.getElementById(
        "dashboard-sidebar"
    );

    const toggleButton = document.getElementById(
        "sidebar-toggle"
    );

    if (!sidebar || !toggleButton) {
        return;
    }

    document.body.classList.add("dashboard-ready");

    // ---------------------------
    // Sidebar state
    // ---------------------------

    function setSidebarState(isOpen) {

        sidebar.classList.toggle(
            "is-open",
            isOpen
        );

        toggleButton.setAttribute(
            "aria-expanded",
            String(isOpen)
        );

        toggleButton.textContent = isOpen
            ? toggleButton.dataset.closeLabel
            : toggleButton.dataset.openLabel;

    }

    // ---------------------------
    // Toggle menu
    // ---------------------------

    toggleButton.addEventListener("click", () => {

        const isOpen = sidebar.classList.contains(
            "is-open"
        );

        setSidebarState(!isOpen);

    });

    // ---------------------------
    // Escape key
    // ---------------------------

    document.addEventListener("keydown", (event) => {

        if (event.key !== "Escape") {
            return;
        }

        if (sidebar.classList.contains("is-open")) {

            setSidebarState(false);

            toggleButton.focus();

        }

        const accountMenu = document.querySelector(
            ".account-menu[open]"
        );

        if (accountMenu) {

            accountMenu.removeAttribute("open");

            accountMenu.querySelector("summary")?.focus();

        }

    });

    // ---------------------------
    // Close account dropdown
    // ---------------------------

    document.addEventListener("click", (event) => {

        const accountMenu = document.querySelector(
            ".account-menu[open]"
        );

        if (
            accountMenu
            && !accountMenu.contains(event.target)
        ) {

            accountMenu.removeAttribute("open");

        }

    });

});