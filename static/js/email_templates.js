"use strict";


// ---------------------------
// Initialize templates module
// ---------------------------

document.addEventListener(
    "DOMContentLoaded",
    () => {

        const page = document.querySelector(
            ".email-templates-page"
        );

        if (!page) {
            return;
        }

        initializeEditor(page);

        initializeVariables(page);

        initializeForms(page);

        initializeCopyButtons(page);

    }
);


// ---------------------------
// HTML editor
// ---------------------------

function initializeEditor(page) {

    const body = page.querySelector(
        "#body"
    );

    const format = page.querySelector(
        "#body_format"
    );

    const toolbar = page.querySelector(
        "#et-html-toolbar"
    );

    if (!body || !format || !toolbar) {
        return;
    }

    const allowedTags = new Set([
        "strong",
        "em",
        "u",
        "p",
        "h2"
    ]);

    function updateToolbar() {

        toolbar.hidden = (
            format.value !== "html"
        );

    }

    format.addEventListener(
        "change",
        updateToolbar
    );

    toolbar.querySelectorAll(
        "[data-tag]"
    ).forEach((button) => {

        button.addEventListener(
            "click",
            () => {

                const tag = button.dataset.tag;

                if (!allowedTags.has(tag)) {
                    return;
                }

                const start = body.selectionStart;

                const end = body.selectionEnd;

                const selected = body.value.slice(
                    start,
                    end
                );

                body.setRangeText(
                    `<${tag}>${selected}</${tag}>`,
                    start,
                    end,
                    "end"
                );

                body.focus();

                body.dispatchEvent(
                    new Event("input")
                );

            }
        );

    });

    updateToolbar();

}


// ---------------------------
// Dynamic variables
// ---------------------------

function initializeVariables(page) {

    const body = page.querySelector(
        "#body"
    );

    const subject = page.querySelector(
        "#subject"
    );

    const input = page.querySelector(
        "#et-variable-name"
    );

    const insertButton = page.querySelector(
        "#et-insert-variable"
    );

    const container = page.querySelector(
        "#et-detected-variables"
    );

    if (
        !body
        || !subject
        || !input
        || !insertButton
        || !container
    ) {
        return;
    }

    function detectVariables() {

        const content = (
            subject.value
            + "\n"
            + body.value
        );

        const pattern = (
            /\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,63})\s*\}\}/g
        );

        const variables = new Set();

        for (const match of content.matchAll(pattern)) {

            variables.add(
                match[1]
            );

            if (variables.size >= 50) {
                break;
            }

        }

        container.replaceChildren();

        [...variables]
            .sort()
            .forEach((name) => {

                const element = document.createElement(
                    "code"
                );

                element.className = "et-variable";

                element.textContent = (
                    "{{ " + name + " }}"
                );

                container.appendChild(
                    element
                );

            });

    }

    insertButton.addEventListener(
        "click",
        () => {

            const name = input.value.trim();

            const valid = (
                /^[A-Za-z_][A-Za-z0-9_]{0,63}$/
                .test(name)
            );

            if (!valid) {

                input.focus();

                input.reportValidity();

                return;

            }

            body.setRangeText(

                "{{ " + name + " }}",

                body.selectionStart,

                body.selectionEnd,

                "end"

            );

            input.value = "";

            body.focus();

            detectVariables();

        }
    );

    body.addEventListener(
        "input",
        detectVariables
    );

    subject.addEventListener(
        "input",
        detectVariables
    );

    detectVariables();

}


// ---------------------------
// Form protection
// ---------------------------

function initializeForms(page) {

    const forms = page.querySelectorAll(
        "form[data-single-submit]"
    );

    forms.forEach((form) => {

        form.addEventListener(
            "submit",
            (event) => {

                if (form.dataset.submitting === "true") {

                    event.preventDefault();

                    return;

                }

                const confirmation = (
                    form.dataset.confirm
                );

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

            }
        );

    });

    window.addEventListener(
        "pageshow",
        () => {

            forms.forEach((form) => {

                delete form.dataset.submitting;

                form.querySelectorAll(
                    "[data-temporary-disabled]"
                ).forEach((button) => {

                    button.disabled = false;

                    delete button.dataset.temporaryDisabled;

                });

            });

        }
    );

}


// ---------------------------
// Copy template references
// ---------------------------

function initializeCopyButtons(page) {

    page.querySelectorAll(
        "[data-copy-target]"
    ).forEach((button) => {

        const originalLabel = (
            button.textContent.trim()
        );

        button.addEventListener(
            "click",
            async () => {

                const target = document.getElementById(
                    button.dataset.copyTarget
                );

                if (!target || !page.contains(target)) {
                    return;
                }

                button.disabled = true;

                try {

                    await navigator.clipboard.writeText(
                        target.textContent.trim()
                    );

                    button.textContent = (
                        button.dataset.copySuccess
                    );

                } catch {

                    button.textContent = (
                        button.dataset.copyError
                    );

                } finally {

                    window.setTimeout(
                        () => {

                            button.textContent = originalLabel;

                            button.disabled = false;

                        },
                        2000
                    );

                }

            }
        );

    });

}

