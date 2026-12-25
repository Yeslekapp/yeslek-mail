"use strict";


// ---------------------------
// History initialization
// ---------------------------

document.addEventListener(
    "DOMContentLoaded",
    () => {

        const page = document.querySelector(
            ".history-page"
        );

        if (!page) {
            return;
        }

        initializeDateFilters(page);

        initializeCopyButtons(page);

    }
);


// ---------------------------
// Date filters
// ---------------------------

function initializeDateFilters(page) {

    const dateFrom = page.querySelector(
        "#date_from"
    );

    const dateTo = page.querySelector(
        "#date_to"
    );

    if (!dateFrom || !dateTo) {
        return;
    }

    function synchronizeDates() {

        if (dateFrom.value) {

            dateTo.min = dateFrom.value;

        } else {

            dateTo.removeAttribute("min");

        }

        if (dateTo.value) {

            dateFrom.max = dateTo.value;

        } else {

            dateFrom.removeAttribute("max");

        }

    }

    dateFrom.addEventListener(
        "change",
        synchronizeDates
    );

    dateTo.addEventListener(
        "change",
        synchronizeDates
    );

    synchronizeDates();

}


// ---------------------------
// Copy reference buttons
// ---------------------------

function initializeCopyButtons(page) {

    const buttons = page.querySelectorAll(
        "[data-copy-target]"
    );

    buttons.forEach((button) => {

        const originalLabel = (
            button.textContent.trim()
        );

        let resetTimer = null;

        button.setAttribute(
            "aria-live",
            "polite"
        );

        button.addEventListener(
            "click",
            async () => {

                const targetId = (
                    button.dataset.copyTarget
                );

                const target = document.getElementById(
                    targetId
                );

                if (!target || !page.contains(target)) {
                    return;
                }

                const value = (
                    target.textContent.trim()
                );

                if (!value) {
                    return;
                }

                if (resetTimer !== null) {

                    window.clearTimeout(
                        resetTimer
                    );

                }

                button.disabled = true;

                try {

                    if (!navigator.clipboard) {

                        throw new Error(
                            "Clipboard unavailable"
                        );

                    }

                    await navigator.clipboard.writeText(
                        value
                    );

                    button.textContent = (
                        button.dataset.copySuccess
                        || originalLabel
                    );

                } catch {

                    button.textContent = (
                        button.dataset.copyError
                        || originalLabel
                    );

                } finally {

                    button.disabled = false;

                    resetTimer = window.setTimeout(
                        () => {

                            button.textContent = (
                                originalLabel
                            );

                            resetTimer = null;

                        },
                        2000
                    );

                }

            }
        );

    });

}