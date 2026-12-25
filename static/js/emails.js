"use strict";


// ---------------------------
// Compose email
// ---------------------------

document.addEventListener("DOMContentLoaded", () => {

    const form = document.getElementById("compose-form");

    if (!form) {
        return;
    }

    const body = document.getElementById("body");

    const format = document.getElementById("body_format");

    const toolbar = document.getElementById("email-toolbar");

    const attachmentInput =
        document.getElementById("attachments");

    const attachmentList =
        document.getElementById("attachment-list");

    const attachmentError =
        document.getElementById("attachment-error");


    // ---------------------------
    // CC and BCC
    // ---------------------------

    const toggleCC = document.getElementById("toggle-cc");

    const ccFields = document.getElementById("email-cc-fields");

    if (toggleCC && ccFields) {

        toggleCC.setAttribute(
            "aria-expanded",
            String(!ccFields.hidden)
        );

        toggleCC.addEventListener("click", () => {

            ccFields.hidden = !ccFields.hidden;

            toggleCC.setAttribute(
                "aria-expanded",
                String(!ccFields.hidden)
            );

        });

    }


    // ---------------------------
    // Editor format
    // ---------------------------

    function updateFormat() {

        if (!toolbar || !format) {
            return;
        }

        toolbar.hidden = format.value !== "html";

    }

    format.addEventListener("change", updateFormat);

    updateFormat();


    // ---------------------------
    // HTML formatting
    // ---------------------------

    toolbar.querySelectorAll("[data-tag]").forEach((button) => {

        button.addEventListener("click", () => {

            const tag = button.dataset.tag;

            const allowedTags = [
                "strong",
                "em",
                "u",
                "p",
                "h2"
            ];

            if (!allowedTags.includes(tag)) {
                return;
            }

            const start = body.selectionStart;

            const end = body.selectionEnd;

            const selected = body.value.substring(
                start,
                end
            );

            const replacement =
                `<${tag}>${selected}</${tag}>`;

            body.setRangeText(
                replacement,
                start,
                end,
                "end"
            );

            body.focus();

            if (!selected) {

                const position = start + tag.length + 2;

                body.setSelectionRange(
                    position,
                    position
                );

            }

        });

    });


    // ---------------------------
    // Attachments
    // ---------------------------

    function validateAttachments() {

        const files = Array.from(
            attachmentInput.files || []
        );

        const maxFileSize = 5 * 1024 * 1024;

        const maxTotalSize = 10 * 1024 * 1024;

        const allowedExtensions = [
            "pdf",
            "png",
            "jpg",
            "jpeg",
            "txt"
        ];

        const totalSize = files.reduce(
            (total, file) => total + file.size,
            0
        );

        const valid = (

            files.length <= 5

            && totalSize <= maxTotalSize

            && files.every((file) => {

                const extension = file.name
                    .split(".")
                    .pop()
                    .toLowerCase();

                return (

                    file.size > 0

                    && file.size <= maxFileSize

                    && allowedExtensions.includes(extension)

                );

            })

        );

        attachmentError.hidden = valid;

        attachmentError.textContent = valid
            ? ""
            : attachmentError.dataset.error;

        attachmentInput.setCustomValidity(
            valid ? "" : attachmentError.dataset.error
        );

        return valid;

    }

    attachmentInput.addEventListener("change", () => {

        attachmentList.replaceChildren();

        const files = Array.from(
            attachmentInput.files || []
        );

        files.forEach((file) => {

            const item = document.createElement("li");

            const size = (
                file.size / 1024 / 1024
            ).toFixed(2);

            item.textContent =
                `${file.name} — ${size} MB`;

            attachmentList.appendChild(item);

        });

        validateAttachments();

    });


    // ---------------------------
    // Escape HTML
    // ---------------------------

    function escapeHTML(value) {

        const element = document.createElement("div");

        element.textContent = value;

        return element.innerHTML;

    }


    // ---------------------------
    // Safe email preview
    // ---------------------------

    const dialog = document.getElementById("email-preview");

    const previewFrame =
        document.getElementById("preview-frame");

    const previewButton =
        document.getElementById("preview-button");

    previewButton.addEventListener("click", () => {

        document.getElementById(
            "preview-sender"
        ).textContent = form.sender_email.value;

        document.getElementById(
            "preview-recipients"
        ).textContent = form.recipients.value;

        document.getElementById(
            "preview-subject"
        ).textContent = form.subject.value;

        const content = format.value === "html"

            ? body.value

            : `<pre style="white-space:pre-wrap;overflow-wrap:anywhere;">${escapeHTML(body.value)}</pre>`;

        previewFrame.srcdoc = `

            <!DOCTYPE html>

            <html>

                <head>

                    <meta charset="UTF-8">

                    <meta
                        http-equiv="Content-Security-Policy"
                        content="default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none';"
                    >

                    <style>

                        body {
                            padding: 20px;
                            font-family: Arial, sans-serif;
                            font-size: 14px;
                            line-height: 1.6;
                            overflow-wrap: anywhere;
                        }

                        img {
                            max-width: 100%;
                            height: auto;
                        }

                    </style>

                </head>

                <body>

                    ${content}

                </body>

            </html>

        `;

        dialog.showModal();

    });


    // ---------------------------
    // Close preview
    // ---------------------------

    function closePreview() {

        dialog.close();

    }

    document.getElementById(
        "close-preview"
    ).addEventListener(
        "click",
        closePreview
    );

    document.getElementById(
        "finish-preview"
    ).addEventListener(
        "click",
        closePreview
    );

    dialog.addEventListener("close", () => {

        previewFrame.srcdoc = "";

    });


    // ---------------------------
    // Prevent duplicate submission
    // ---------------------------

    form.addEventListener("submit", (event) => {

        if (event.defaultPrevented) {
            return;
        }

        if (!validateAttachments()) {

            event.preventDefault();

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


    // ---------------------------
    // Restore form state
    // ---------------------------

    window.addEventListener("pageshow", () => {

        delete form.dataset.submitting;

        form.querySelectorAll(
            '[data-auto-disabled="true"]'
        ).forEach((button) => {

            button.disabled = false;

            delete button.dataset.autoDisabled;

        });

    });

});