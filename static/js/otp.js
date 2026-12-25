"use strict";

document.addEventListener("DOMContentLoaded", () => {

    // ---------------------------
    // OTP input
    // ---------------------------

    const otpInput = document.getElementById("code");

    if (otpInput) {

        const normalizeOTP = () => {

            otpInput.value = otpInput.value
                .replace(/[^0-9]/g, "")
                .slice(0, 4);

        };

        otpInput.addEventListener(
            "input",
            normalizeOTP
        );

        normalizeOTP();

    }

    // ---------------------------
    // Prevent duplicate verification
    // ---------------------------

    const otpForm = otpInput?.closest("form");

    if (otpForm) {

        const verifyButton = otpForm.querySelector(
            'button[type="submit"]'
        );

        let submitting = false;

        otpForm.addEventListener("submit", (event) => {

            if (submitting) {

                event.preventDefault();

                return;

            }

            if (!otpForm.checkValidity()) {

                event.preventDefault();

                otpForm.reportValidity();

                return;

            }

            submitting = true;

            if (verifyButton) {

                verifyButton.disabled = true;

                verifyButton.setAttribute(
                    "aria-busy",
                    "true"
                );

            }

        });

        window.addEventListener("pageshow", () => {

            submitting = false;

            if (verifyButton) {

                verifyButton.disabled = false;

                verifyButton.removeAttribute(
                    "aria-busy"
                );

            }

        });

    }

    // ---------------------------
    // Resend countdown
    // ---------------------------

    const resendButton = document.getElementById(
        "resend-button"
    );

    if (!resendButton) {

        return;

    }

    const initialWait = Math.max(
        0,
        Number.parseInt(
            resendButton.dataset.wait,
            10
        ) || 0
    );

    const readyText =
        resendButton.dataset.ready ||
        resendButton.textContent.trim();

    const countdownText =
        resendButton.dataset.countdown ||
        "{time}";

    const deadline =
        Date.now() + initialWait * 1000;

    let timerId = null;

    let resending = false;

    // ---------------------------
    // Stop countdown
    // ---------------------------

    function stopCountdown() {

        if (timerId !== null) {

            window.clearInterval(timerId);

            timerId = null;

        }

    }

    // ---------------------------
    // Update countdown
    // ---------------------------

    function updateCountdown() {

        const remaining = Math.max(

            0,

            Math.ceil(
                (deadline - Date.now()) / 1000
            )

        );

        if (remaining === 0) {

            resendButton.disabled = resending;

            resendButton.textContent = readyText;

            stopCountdown();

            return;

        }

        const minutes = String(

            Math.floor(remaining / 60)

        ).padStart(2, "0");

        const seconds = String(

            remaining % 60

        ).padStart(2, "0");

        const time = `${minutes}:${seconds}`;

        resendButton.disabled = true;

        resendButton.textContent =
            countdownText.replace(
                "{time}",
                time
            );

    }

    // ---------------------------
    // Prevent duplicate resend
    // ---------------------------

    const resendForm = resendButton.closest("form");

    if (resendForm) {

        resendForm.addEventListener(
            "submit",
            (event) => {

                if (
                    resending ||
                    Date.now() < deadline
                ) {

                    event.preventDefault();

                    return;

                }

                resending = true;

                resendButton.disabled = true;

                resendButton.setAttribute(
                    "aria-busy",
                    "true"
                );

            }
        );

    }

    // ---------------------------
    // Start countdown
    // ---------------------------

    updateCountdown();

    if (Date.now() < deadline) {

        timerId = window.setInterval(
            updateCountdown,
            250
        );

    }

    // ---------------------------
    // Browser navigation
    // ---------------------------

    window.addEventListener("pageshow", () => {

        resending = false;

        resendButton.removeAttribute(
            "aria-busy"
        );

        updateCountdown();

        if (
            Date.now() < deadline &&
            timerId === null
        ) {

            timerId = window.setInterval(
                updateCountdown,
                250
            );

        }

    });

    document.addEventListener(
        "visibilitychange",
        () => {

            if (!document.hidden) {

                updateCountdown();

            }

        }
    );

});