"use strict";


// ---------------------------
// Statistics initialization
// ---------------------------

document.addEventListener("DOMContentLoaded", () => {

    const page = document.querySelector(
        ".statistics-page"
    );

    if (!page) {
        return;
    }

    initializeStatisticsFilters();

    const element = document.getElementById(
        "statistics-data"
    );

    if (!element) {
        return;
    }

    let data;

    try {

        data = JSON.parse(element.textContent);

    } catch (error) {

        console.error(
            "Invalid statistics data"
        );

        return;

    }

    const locale = (
        data.locale === "en"
        ? "en-GB"
        : "fr-FR"
    );

    const formatter = new Intl.NumberFormat(
        locale
    );

    formatStatisticsNumbers(
        page,
        formatter
    );

    const activityCanvas = document.getElementById(
        "statistics-activity-chart"
    );

    const statusCanvas = document.getElementById(
        "statistics-status-chart"
    );

    const tooltip = document.getElementById(
        "statistics-chart-tooltip"
    );

    let frame = null;

    function redraw() {

        if (frame !== null) {

            cancelAnimationFrame(frame);

        }

        frame = requestAnimationFrame(() => {

            drawActivityChart(
                activityCanvas,
                data,
                formatter,
                locale
            );

            drawStatusChart(
                statusCanvas,
                data,
                formatter
            );

            frame = null;

        });

    }

    redraw();

    if (typeof ResizeObserver !== "undefined") {

        const observer = new ResizeObserver(
            redraw
        );

        if (activityCanvas?.parentElement) {

            observer.observe(
                activityCanvas.parentElement
            );

        }

        if (statusCanvas?.parentElement) {

            observer.observe(
                statusCanvas.parentElement
            );

        }

    } else {

        window.addEventListener(
            "resize",
            redraw
        );

    }

    initializeChartTooltip(
        activityCanvas,
        tooltip,
        data,
        formatter,
        locale
    );

});


// ---------------------------
// Chart colors
// ---------------------------

const STATISTICS_COLORS = Object.freeze({

    sent: "#2459df",
    delivered: "#16a34a",
    failed: "#dc2626",
    queued: "#f59e0b",
    sending: "#06b6d4",
    bounced: "#ea580c",
    uncertain: "#94a3b8"

});


// ---------------------------
// Filters
// ---------------------------

function initializeStatisticsFilters() {

    const period = document.getElementById(
        "period"
    );

    const dates = document.getElementById(
        "statistics-custom-dates"
    );

    const start = document.getElementById(
        "start"
    );

    const end = document.getElementById(
        "end"
    );

    if (!period || !dates || !start || !end) {

        return;

    }

    function update() {

        const custom = (
            period.value === "custom"
        );

        dates.hidden = !custom;

        start.disabled = !custom;
        end.disabled = !custom;

        start.required = custom;
        end.required = custom;

        if (start.value) {

            end.min = start.value;

        } else {

            end.removeAttribute("min");

        }

        if (end.value) {

            start.max = end.value;

        } else {

            start.removeAttribute("max");

        }

    }

    period.addEventListener(
        "change",
        update
    );

    start.addEventListener(
        "change",
        update
    );

    end.addEventListener(
        "change",
        update
    );

    update();

}


// ---------------------------
// Number formatting
// ---------------------------

function formatStatisticsNumbers(
    page,
    formatter
) {

    page.querySelectorAll(
        "[data-number]"
    ).forEach((element) => {

        const number = Number(
            element.dataset.number
        );

        if (Number.isFinite(number)) {

            element.textContent = (
                formatter.format(number)
            );

        }

    });

}


// ---------------------------
// Canvas preparation
// ---------------------------

function prepareCanvas(canvas) {

    if (!canvas) {

        return null;

    }

    const rect = canvas.getBoundingClientRect();

    const width = Math.floor(rect.width);

    const height = Math.floor(rect.height);

    if (width <= 0 || height <= 0) {

        return null;

    }

    const ratio = Math.min(
        window.devicePixelRatio || 1,
        3
    );

    canvas.width = Math.round(
        width * ratio
    );

    canvas.height = Math.round(
        height * ratio
    );

    const context = canvas.getContext("2d");

    if (!context) {

        return null;

    }

    context.setTransform(
        ratio, 0, 0, ratio, 0, 0
    );

    context.clearRect(
        0, 0, width, height
    );

    return {
        context,
        width,
        height
    };

}


// ---------------------------
// Date formatting
// ---------------------------

function formatChartDate(
    value,
    locale,
    interval
) {

    const date = new Date(
        `${value}T00:00:00Z`
    );

    if (Number.isNaN(date.getTime())) {

        return value;

    }

    const options = (
        interval === "month"
        ? {
            month: "short",
            year: "numeric"
        }
        : {
            day: "numeric",
            month: "short"
        }
    );

    return new Intl.DateTimeFormat(
        locale,
        {
            ...options,
            timeZone: "UTC"
        }
    ).format(date);

}


// ---------------------------
// Chart scale
// ---------------------------

function getChartMaximum(value) {

    if (value <= 4) {

        return 4;

    }

    const magnitude = Math.pow(
        10,
        Math.floor(Math.log10(value / 4))
    );

    const normalized = (
        value / 4 / magnitude
    );

    const step = (
        normalized <= 1 ? 1 :
        normalized <= 2 ? 2 :
        normalized <= 5 ? 5 : 10
    );

    return step * magnitude * 4;

}


// ---------------------------
// Activity line chart
// ---------------------------

function drawActivityChart(
    canvas,
    data,
    formatter,
    locale
) {

    const prepared = prepareCanvas(canvas);

    if (!prepared) {

        return;

    }

    const {
        context,
        width,
        height
    } = prepared;

    const rows = Array.isArray(data.activity)
        ? data.activity
        : [];

    const keys = [
        "sent",
        "delivered",
        "failed"
    ];

    const maximum = getChartMaximum(
        Math.max(
            0,
            ...rows.flatMap((row) => {

                return keys.map((key) => {

                    return Number(row[key]) || 0;

                });

            })
        )
    );

    const left = Math.min(
        90,
        Math.max(
            42,
            formatter.format(maximum).length * 8 + 14
        )
    );

    const padding = {
        top: 16,
        right: 16,
        bottom: 34,
        left
    };

    const plotWidth = Math.max(
        1,
        width - padding.left - padding.right
    );

    const plotHeight = Math.max(
        1,
        height - padding.top - padding.bottom
    );

    context.font = "11px system-ui, sans-serif";

    context.lineWidth = 1;

    context.strokeStyle = "#e2e8f0";

    context.fillStyle = "#64748b";

    context.textAlign = "right";

    context.textBaseline = "middle";

    for (let index = 0; index <= 4; index++) {

        const value = maximum / 4 * index;

        const y = (
            padding.top
            + plotHeight
            - plotHeight * index / 4
        );

        context.beginPath();

        context.moveTo(
            padding.left,
            y
        );

        context.lineTo(
            width - padding.right,
            y
        );

        context.stroke();

        context.fillText(
            formatter.format(value),
            padding.left - 10,
            y
        );

    }

    function getX(index) {

        if (rows.length <= 1) {

            return (
                padding.left + plotWidth / 2
            );

        }

        return (
            padding.left
            + plotWidth * index / (rows.length - 1)
        );

    }

    function getY(value) {

        return (
            padding.top
            + plotHeight
            - value / maximum * plotHeight
        );

    }

    const labelCount = Math.max(
        2,
        Math.floor(plotWidth / 90)
    );

    const labelStep = Math.max(
        1,
        Math.ceil(
            (rows.length - 1)
            / (labelCount - 1)
        )
    );

    context.textAlign = "center";

    context.textBaseline = "top";

    rows.forEach((row, index) => {

        if (index % labelStep !== 0) {

            return;

        }

        context.fillText(
            formatChartDate(
                row.date,
                locale,
                data.interval
            ),
            getX(index),
            height - 23
        );

    });

    keys.forEach((key) => {

        context.strokeStyle = (
            STATISTICS_COLORS[key]
        );

        context.fillStyle = (
            STATISTICS_COLORS[key]
        );

        context.lineWidth = 2.3;

        context.lineJoin = "round";

        context.lineCap = "round";

        context.beginPath();

        rows.forEach((row, index) => {

            const x = getX(index);

            const y = getY(
                Number(row[key]) || 0
            );

            if (index === 0) {

                context.moveTo(x, y);

            } else {

                context.lineTo(x, y);

            }

        });

        context.stroke();

        if (rows.length <= 31) {

            rows.forEach((row, index) => {

                context.beginPath();

                context.arc(
                    getX(index),
                    getY(Number(row[key]) || 0),
                    2.7,
                    0,
                    Math.PI * 2
                );

                context.fill();

            });

        }

    });

    canvas.statisticsPlot = {
        left: padding.left,
        width: plotWidth
    };

}


// ---------------------------
// Status donut chart
// ---------------------------

function drawStatusChart(
    canvas,
    data,
    formatter
) {

    const prepared = prepareCanvas(canvas);

    if (!prepared) {

        return;

    }

    const {
        context,
        width,
        height
    } = prepared;

    const total = Number(data.total) || 0;

    const centerX = width / 2;

    const centerY = height / 2;

    const radius = Math.max(
        10,
        Math.min(width, height) / 2 - 20
    );

    const lineWidth = Math.min(
        24,
        radius * 0.28
    );

    context.lineWidth = lineWidth;

    context.strokeStyle = "#e2e8f0";

    context.beginPath();

    context.arc(
        centerX,
        centerY,
        radius,
        0,
        Math.PI * 2
    );

    context.stroke();

    if (total > 0) {

        let angle = -Math.PI / 2;

        Object.entries(
            data.statuses || {}
        ).forEach(([status, value]) => {

            const count = Number(value) || 0;

            if (count <= 0) {

                return;

            }

            const length = (
                count / total * Math.PI * 2
            );

            context.strokeStyle = (
                STATISTICS_COLORS[status]
                || "#94a3b8"
            );

            context.beginPath();

            context.arc(
                centerX,
                centerY,
                radius,
                angle,
                angle + length
            );

            context.stroke();

            angle += length;

        });

    }

    context.textAlign = "center";

    context.textBaseline = "middle";

    context.fillStyle = "#111827";

    context.font = (
        "700 26px system-ui, sans-serif"
    );

    context.fillText(
        formatter.format(total),
        centerX,
        centerY - 8,
        radius * 1.5
    );

    context.fillStyle = "#64748b";

    context.font = (
        "12px system-ui, sans-serif"
    );

    context.fillText(
        data.labels.total,
        centerX,
        centerY + 17,
        radius * 1.5
    );

}


// ---------------------------
// Activity tooltip
// ---------------------------

function initializeChartTooltip(
    canvas,
    tooltip,
    data,
    formatter,
    locale
) {

    if (!canvas || !tooltip) {

        return;

    }

    const original = tooltip.textContent.trim();

    const rows = Array.isArray(data.activity)
        ? data.activity
        : [];

    canvas.addEventListener(
        "pointermove",
        (event) => {

            const plot = canvas.statisticsPlot;

            if (!plot || !rows.length) {

                return;

            }

            const rect = (
                canvas.getBoundingClientRect()
            );

            const position = (
                event.clientX
                - rect.left
                - plot.left
            );

            const fraction = Math.max(
                0,
                Math.min(
                    1,
                    position / plot.width
                )
            );

            const index = Math.round(
                fraction * (rows.length - 1)
            );

            const row = rows[index];

            const date = formatChartDate(
                row.date,
                locale,
                data.interval
            );

            tooltip.textContent = [
                date,
                `${data.labels.sent}: ${
                    formatter.format(row.sent)
                }`,
                `${data.labels.delivered}: ${
                    formatter.format(row.delivered)
                }`,
                `${data.labels.failed}: ${
                    formatter.format(row.failed)
                }`
            ].join(" · ");

        }
    );

    canvas.addEventListener(
        "pointerleave",
        () => {

            tooltip.textContent = original;

        }
    );

}